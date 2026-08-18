/* Fate Reader — client logic.
 *
 * Four things: capture birth data (typed or spoken), confirm/edit it, render the computed chart the
 * server casts, and drive the AI readings + chat. The chart is held in `state` and posted back on
 * every AI call so the server stays stateless.
 *
 * Bilingual (Vietnamese default, English optional) via the STR dictionary + t(); the current
 * language is persisted in localStorage and sent to the server on every AI call so the readings come
 * back in the chosen language. Voice uses the browser's Web Speech API (vi-VN / en-US to match the
 * language); it is progressive — when unsupported the mic buttons hide and typing still works. Every
 * mic press now surfaces immediate status ("listening", the heard text, or a clear error), which is
 * what the button was missing before.
 */
(function () {
  "use strict";

  var BASE = "/fate_reader";
  var $ = function (id) { return document.getElementById(id); };

  var state = {
    birth: null, // { day, month, year, hour, gender }
    chart: null,
    aiEnabled: false,
    // Which report pipeline the server said is authoritative (from /config). The client stores the
    // server's answer and never computes one: routing is a server decision (§4 of the route
    // authority wiring), and "OLD_REPORT" is what a page assumes when /config could not be read.
    reportFramework: "OLD_REPORT",
    chatHistory: [],
    saveEnabled: false, // accounts + database both configured
    emailEnabled: false, // ACS email configured -> the share-by-email panel is available
    pdfEnabled: false,  // fpdf2 + its embedded font present -> the PDF export panel is available
    authed: false,      // the visitor is signed in
    savedCharts: [],    // this user's saved charts (summaries)
    savedFilter: "",    // the current saved-charts filter query (by name)
    savedPage: 1,       // current page of the saved-charts list (5 per page)
    compareTargets: [], // the user's own saved charts offered for comparison
    loadedSavedId: null, // id of the saved chart currently loaded, if any (excluded from compare)
    loadedSavedName: null, // name of the saved chart currently loaded, shown in the save panel
    shareStatusKey: null, // identity of the chart the share-email status message belongs to, so a
                          // "sent" (or error) note never lingers when a different chart is shown
    pdfStatusKey: null,   // the same, for the PDF export panel's status line
    pdfFile: null,        // the last generated PDF, kept as a File so the native share sheet can send
                          // the *file* itself. { file, key } — key is currentShareKey(), so a file
                          // belonging to a chart that is no longer on screen is dropped, never shared.
    lastCompareId: null, // otherId of the comparison currently shown, so a language switch can redo it
    compareDetail: null, // cached đại-vận-based deep comparison reading, cleared when the pair changes
    tr: {},             // {vi: en} translation map for the English chart board (empty in Vietnamese)
    aspectDetails: {},  // {aspectKey: detailText} deep readings fetched lazily when a card is expanded
    aspectGroups: null, // server-owned grouping of the summary layer (from /config), loaded in groups
    aspectsRun: 0,      // generation counter for the aspects panel — a response from an older run is
    daiVanRun: 0,       // dropped rather than rendered into the panel that replaced it (same for đại vận)
    voiceAzure: false,  // Azure Speech server-token dictation available for the chat (config.voice)
    speechSdkUrl: "",   // URL of the vendored Speech SDK bundle, loaded on demand
    // Reading progress for the loaded saved chart: which interpretation sections the reader has
    // opened. Persisted to the server (per saved chart) so re-opening resumes where they left off.
    // Language-independent — it records *which* sections were seen, not their text.
    progress: null,     // {aspectsLoaded, daiVanLoaded, aspects:[keys], periods:[indexes]}
    restoringProgress: false, // true while replaying saved progress, so the replay doesn't re-save
  };

  var PENDING_KEY = "fate_reader.pending"; // a cast chart stashed across the sign-in round-trip
  var SAVED_PAGE_SIZE = 5; // saved charts shown per page before paginating
  var _progressTimer = null; // debounce handle for persisting progress

  // --- Language -----------------------------------------------------------

  var LANG_KEY = "fate_reader.lang";
  var lang = "vi";
  try {
    var saved = window.localStorage.getItem(LANG_KEY);
    if (saved === "vi" || saved === "en") lang = saved;
  } catch (e) { /* localStorage may be unavailable */ }

  var STR = {
    vi: {
      "doc.title": "Fate Reader — Tử Vi",
      "hero.lede": "Lập lá số tử vi từ ngày giờ sinh — nhập bằng giọng nói hoặc bàn phím.",
      "voice.label": "Nói thông tin",
      "voice.hint": "Ví dụ: “ngày 11 tháng 8 năm 1990, giờ 10 sáng, nam”.",
      "voice.unsupported": "Trình duyệt này không hỗ trợ nhập bằng giọng nói — hãy gõ thông tin bên dưới.",
      "voice.listening": "Đang nghe… hãy nói, rồi mình sẽ điền giúp bạn.",
      "voice.heard": "Đã nghe:",
      "voice.couldNotStart": "Không bắt đầu ghi âm được. Vui lòng thử lại.",
      "voice.err.notAllowed": "Trình duyệt chưa được cấp quyền micro. Hãy cho phép micro rồi thử lại.",
      "voice.err.noSpeech": "Chưa nghe thấy giọng nói. Hãy nhấn nút và nói lại.",
      "voice.err.network": "Lỗi mạng khi nhận dạng giọng nói. Kiểm tra kết nối rồi thử lại.",
      "voice.err.noMic": "Không tìm thấy micro. Hãy kiểm tra thiết bị.",
      "voice.err.generic": "Ghi âm bị gián đoạn. Vui lòng thử lại.",
      "field.date": "Ngày sinh (dương lịch)",
      "field.hour": "Giờ sinh",
      "field.gender": "Giới tính",
      "gender.male": "Nam",
      "gender.female": "Nữ",
      "submit.record": "Ghi nhận thông tin",
      "confirm.title": "Xác nhận thông tin",
      "edit.day": "Ngày",
      "edit.month": "Tháng",
      "edit.year": "Năm",
      "edit.hour": "Giờ",
      "edit.gender": "Giới tính",
      "confirm.ok": "Đúng rồi, lập lá số",
      "confirm.edit": "Chỉnh sửa",
      "confirm.editApply": "Xong",
      "confirm.voice": "🎙️ Sửa bằng giọng nói",
      "panel.aspects.title": "Luận giải theo khía cạnh",
      "panel.aspects.btn": "Xem tóm tắt",
      "panel.report.title": "Báo cáo tổng hợp",
      "panel.report.loading": "Đang dựng báo cáo…",
      "panel.report.fail": "Không dựng được báo cáo theo khung mới.",
      "panel.daivan.title": "Tử vi theo đại vận",
      "panel.daivan.btn": "Xem đại vận",
      "panel.chat.title": "Đối thoại với AI",
      "panel.export.title": "Xuất thông tin",
      "export.intro": "Ngày sinh, giờ sinh và giới tính đã chuẩn hoá — dùng để lưu hoặc chia sẻ.",
      "export.copy": "Sao chép",
      "export.download": "Tải xuống",
      "export.copied": "Đã sao chép vào bộ nhớ tạm.",
      "export.copyFail": "Không sao chép được — hãy chọn và sao chép thủ công.",
      "export.saved": "Đã tải tệp thông tin.",
      "export.heading": "Fate Reader — Thông tin lá số",
      "export.gender": "Giới tính",
      "export.date": "Ngày sinh (dương lịch)",
      "export.hour": "Giờ sinh",
      "export.lunar": "Âm lịch",
      "export.cuc": "Cục & Mệnh – Thân",
      "panel.share.title": "Chia sẻ qua email",
      "share.intro": "Chọn những phần bạn muốn gửi, rồi nhập email người nhận.",
      "share.toLabel": "Email người nhận",
      "share.toPh": "ten@vidu.com",
      "share.noteLabel": "Lời nhắn (không bắt buộc)",
      "share.notePh": "Vài dòng gửi kèm cho người nhận…",
      "share.send": "Gửi email",
      "share.sending": "Đang gửi…",
      "share.sent": "Đã gửi email tới {to}.",
      "share.noSection": "Hãy chọn ít nhất một phần để gửi.",
      "share.badEmail": "Địa chỉ email không hợp lệ.",
      "share.fail": "Không gửi được email. Vui lòng thử lại.",
      "share.sec.chart": "Lá số (hình ảnh)",
      "share.selectAll": "Chọn tất cả",
      "share.subject": "Lá số tử vi — {who}",
      "share.emailTitle": "Lá số tử vi",
      "share.emailBirth": "Ngày sinh",
      "share.emailNote": "Lời nhắn",
      "share.emailChartNote": "Hình lá số được đính kèm trong email này.",
      "share.emailFrom": "Gửi từ Fate Reader",
      "panel.pdf.title": "Xuất file PDF",
      "pdf.intro": "Chọn những phần bạn muốn đưa vào file PDF, rồi tải về hoặc chia sẻ thẳng vào WhatsApp, Slack…",
      "pdf.noteLabel": "Lời nhắn trong file (không bắt buộc)",
      "pdf.notePh": "Vài dòng ghi chú in kèm trong file PDF…",
      "pdf.export": "Tạo file PDF",
      "pdf.making": "Đang tạo file PDF…",
      "pdf.saved": "Đã tải file PDF về máy.",
      "pdf.noSection": "Hãy chọn ít nhất một phần để xuất.",
      "pdf.fail": "Không tạo được file PDF. Vui lòng thử lại.",
      "pdf.share": "Chia sẻ file PDF",
      "pdf.download": "Tải về máy",
      "pdf.ready": "Đã tạo xong file PDF. Nhấn “Chia sẻ file PDF” để gửi thẳng vào WhatsApp, Slack, Zalo…",
      "pdf.shared": "Đã chia sẻ file PDF.",
      "pdf.shareFail": "Không mở được bảng chia sẻ, nên file PDF đã được tải về máy.",
      "panel.save.title": "Lưu vào tài khoản",
      "save.currentTitle": "Lá số đã lưu",
      "save.currentLabel": "Tên đã lưu",
      "save.signinHint": "Đăng nhập để lưu lá số này vào tài khoản của bạn.",
      "save.signin": "Đăng nhập để lưu",
      "save.nameLabel": "Tên bộ lá số",
      "save.namePh": "Ví dụ: Lá số của tôi",
      "save.voice.title": "Đặt tên bằng giọng nói",
      "save.save": "Lưu lá số",
      "save.saving": "Đang lưu…",
      "save.saved": "Đã lưu vào tài khoản.",
      "save.needName": "Vui lòng đặt tên cho bộ lá số.",
      "save.fail": "Không lưu được. Vui lòng thử lại.",
      "saved.title": "Lá số đã lưu",
      "saved.load": "Mở",
      "saved.delete": "Xoá",
      "saved.deleteConfirm": "Xoá bộ lá số đã lưu này?",
      "saved.rename": "Đổi tên",
      "saved.renamePrompt": "Nhập tên mới cho bộ lá số:",
      "saved.renameFail": "Không đổi được tên lá số.",
      "saved.empty": "Chưa có lá số nào được lưu.",
      "saved.loadFail": "Không mở được lá số đã lưu.",
      "saved.filterPh": "Lọc lá số theo tên…",
      "saved.filterClear": "Xoá bộ lọc",
      "saved.noMatch": "Không có lá số nào khớp với bộ lọc.",
      "saved.pagePrev": "Trước",
      "saved.pageNext": "Sau",
      "saved.pageInfo": "Trang {page}/{pages}",
      "chat.intro": "Hỏi bất cứ điều gì về lá số — giải thích thuật ngữ, tên sao, hay ý nghĩa luận giải.",
      "chat.disabled": "Tính năng luận giải bằng AI hiện chưa được bật trên máy chủ. Lá số phía trên vẫn đầy đủ.",
      "chat.placeholder": "Ví dụ: Sao Thất Sát nghĩa là gì?",
      "chat.voice.title": "Hỏi bằng giọng nói",
      "chat.rec.prep": "Đang chuẩn bị micro…",
      "chat.rec.listening": "Đang ghi âm… nhấn lại để dừng.",
      "chat.rec.heard": "Đã nghe:",
      "chat.rec.summarizing": "Đang xử lý câu nói…",
      "chat.rec.updated": "Đã điền câu hỏi từ giọng nói của bạn.",
      "chat.rec.empty": "Chưa nghe thấy giọng nói. Hãy thử lại.",
      "chat.rec.error": "Không xử lý được câu nói. Vui lòng thử lại.",
      "chat.rec.stopped": "Ghi âm đã dừng",
      "chat.send": "Gửi",
      "panel.compare.title": "So sánh lá số",
      "compare.intro": "Chọn một lá số đã lưu — của bạn hoặc của người khác — để xem hai lá số tương hợp hay xung khắc ở đâu.",
      "compare.signinHint": "Đăng nhập để so sánh lá số hiện tại với các lá số đã lưu.",
      "compare.signin": "Đăng nhập",
      "compare.pick": "Lá số để so sánh",
      "compare.groupOwn": "Lá số của bạn",
      "compare.groupOthers": "Lá số của người khác",
      "compare.selfTag": "của bạn",
      "compare.go": "So sánh",
      "compare.comparing": "Đang so sánh…",
      "compare.empty": "Chưa có lá số nào đã lưu để so sánh. Hãy lưu một lá số trước.",
      "compare.fail": "Không so sánh được. Vui lòng thử lại.",
      "compare.needPick": "Vui lòng chọn một lá số để so sánh.",
      "compare.score": "Mức độ hợp",
      "compare.overall": "Tổng quan",
      "compare.detailTitle": "Luận giải chi tiết",
      "compare.harmonies": "Điểm tương hợp",
      "compare.conflicts": "Điểm xung khắc",
      "compare.neutral": "Ghi chú",
      "compare.analysis": "Luận giải của AI",
      "compare.anon": "một người dùng ẩn danh",
      "compare.withWho": "So với: ",
      "compare.optNoName": "Lá số không tên",
      "restart": "Lập lá số khác",
      "err.needDate": "Vui lòng chọn ngày sinh.",
      "err.castFail": "Không lập được lá số.",
      "err.casting": "Đang lập lá số…",
      "err.conn": "Có lỗi kết nối. Vui lòng thử lại.",
      "read.loading": "Đang luận giải…",
      "read.loadingPart": "Đã xong {done}/{total} mục — các mục còn lại vẫn đang được luận giải…",
      "read.refreshingPart": "Đang tạo lại — đã xong {done}/{total} mục…",
      "read.retryPart": "Thử lại phần này",
      "read.loadingDaiVan": "Đang luận giải đại vận…",
      "read.refresh": "Làm mới",
      "read.refreshHint": "Tạo lại luận giải mới, không dùng bản đã lưu",
      "read.refreshing": "Đang tạo lại luận giải…",
      "read.loadingDaiVanDetail": "Đang luận giải đại vận này…",
      "step.queued": "Đang chờ tới lượt…",
      "step.aspects": "Luận {names}",
      "step.daivanPeriods": "Lập bảng đại vận",
      "step.daivanPeriod": "Luận đại vận {names}",
      "step.daivanStory": "Kể lại bằng hình ảnh",
      "step.detail": "Luận chi tiết {name}",
      "step.detailPlain": "Viết phần nói gọn",
      "step.daivanDetailYears": "Luận từng năm trong vận",
      "step.failed": "{label} — chưa xong",
      "steps.title": "Đang thực hiện",
      "daivan.summaryTitle": "Tổng quan đại vận",
      "daivan.detailHint": "Chạm vào một đại vận để xem luận giải chi tiết từng năm.",
      "daivan.periodWord": "Đại vận",
      "daivan.ageUnit": "tuổi",
      "daivan.palaceWord": "cung",
    "daivan.hoaWord": "Tứ hóa của vận",
    "daivan.canWord": "can",
      "read.fail": "Không luận giải được.",
      "read.conn": "Lỗi kết nối.",
      "read.empty": "Chưa có nội dung luận giải.",
      "read.summaryHint": "Tóm tắt các khía cạnh — bấm một khía cạnh để xem luận giải chi tiết.",
      "read.detailShow": "Xem chi tiết",
      "read.detailHide": "Thu gọn",
      "read.detailLoading": "Đang luận giải chi tiết…",
      "read.detailFail": "Không luận giải chi tiết được.",
      "basis.title": "Cơ sở luận giải & quy tắc áp dụng",
      "basis.show": "Xem cơ sở luận giải",
      "basis.hide": "Thu gọn",
      "basis.loading": "Đang lấy cơ sở luận giải…",
      "basis.fail": "Chưa lấy được cơ sở luận giải.",
      "basis.rules": "Các quy tắc đã sử dụng",
      "basis.ruleset": "Bộ quy tắc",
      "basis.sources": "Nguồn từng module",
      "basis.appliedTo": "Áp dụng cho",
      "basis.school": "Lựa chọn trường phái",
      "basis.exceptions": "Ngoại lệ",
      "basis.allowed": "Phạm vi được phép kết luận",
      "basis.open": "Tổ hợp chưa có quy tắc được dẫn nguồn",
      "basis.pipeline": "Dây chuyền xử lý",
      "chat.thinking": "…",
      "chat.fail": "Xin lỗi, chưa trả lời được.",
      "sum.solar": "Dương lịch",
      "sum.lunar": "Âm lịch",
      "sum.leap": " (nhuận)",
      "sum.yearWord": " — năm ",
      "sum.cuc": "Cục & Mệnh – Thân",
      "sum.cucBody1": ". Mệnh tại ",
      "sum.cucBody2": ", Thân tại ",
      "sum.nguhanh": "Ngũ hành",
      "sum.thapThan": "Thập thần",
      "sum.nhatChu": "Nhật chủ",
      "sum.nguyetLenh": "Nguyệt lệnh",
      "sum.thongCan": "Thông căn",
      "sum.monthLifts": "có nâng nhật chủ",
      "sum.monthNoLift": "không nâng nhật chủ",
      "sum.rootFirm": "gốc chắc",
      "sum.rootSome": "có gốc nhưng không phải gốc mạnh",
      "sum.rootNone": "không có gốc trong bốn địa chi",
      "sum.nguhanhNote": "Cột đếm là bảng kiểm kê; cột thập thần là quan hệ với nhật can — phần luận đọc theo cột này.",
      "sum.strength": "Mạnh yếu",
      "sum.strengthNote": "Cột đếm ở trên KHÔNG quyết định mạnh yếu. Mỗi phán định dưới đây do bộ quy tắc bên dưới sinh ra, xét ba cửa: đắc lệnh (nguyệt lệnh), thông căn (tàng can), thấu can (thiên can).",
      "sum.strengthRule": "Quy tắc",
      "sum.strengthSeason": "Trạng thái mùa",
      "sum.strengthCount": "số đếm (tham chiếu)",
      "sum.gatePass": "đạt",
      "sum.gateFail": "không đạt",
      "sum.banMenh": "Bản mệnh",
      "sum.tuTru": "Tứ trụ (bát tự)",
      "sum.tuTruNote": "Bảng ngũ hành trên được tính từ tứ trụ này.",
      "sum.personality": "Nét tính cách nổi bật",
      "sum.chuSao": "Cân lượng & sao chủ",
      "sum.canLuong": "Cân lượng",
      "sum.menhChu": "Chủ mệnh",
      "sum.thanChu": "Chủ thân",
      "sum.laiNhan": "Lai nhân cung",
      "sum.namXem": "Năm xem",
      "sum.tuoi": " tuổi",
      "sum.method": "Cơ sở tính toán & phiên bản",
      "sum.prov": "Cơ sở luận giải & phạm vi dữ liệu",
      "sum.provYears": "năm",
      "sum.provRule": "Chỉ năm đã an đủ lưu niên mới được đọc như một kết luận lưu niên đầy đủ. Các năm còn lại đọc theo can chi năm và bàn đại vận, và không xếp hạng hơn kém với nhau.",
      "sum.variance": "Điểm các phái bất đồng",
      "sum.varianceHere": " an vào ",
      "sum.varianceAlt": "; bảng ",
      "sum.varianceAlt2": " an vào ",
      "sum.varianceSame": " Hai phương án cùng rơi một cung nên không đổi cách luận.",
      // A Hóa Khoa sharing a palace with its own stem's Hóa Kỵ is a *fact about where the two land*
      // and nothing more. It used to be shipped here as the verdict "Khoa giải Kỵ, cung đó phải luận
      // nhẹ đi" — which is a synthesis this ruleset has no named rule for, so the validated reading
      // reported NO_SYNTHESIS_RULE for the very same pair a few pages later. One document said both.
      // The card now states the co-location and the no-rule status, which is what the engine holds.
      "sum.varianceKhoa": " Ở bản này Hóa Khoa rơi đồng cung với Hóa Kỵ. Đó là một dữ kiện về vị trí, không phải kết luận: bộ quy tắc chưa có quy tắc có tên cho tổ hợp này, nên hai hóa được đọc thành hai lớp độc lập.",
      "sum.varianceKhoaAlt": " Theo bảng kia, Hóa Khoa mới rơi đồng cung với Hóa Kỵ; bảng đang dùng thì không. Đó chỉ là khác biệt vị trí — bộ quy tắc chưa có quy tắc có tên cho tổ hợp này.",
      "sum.varianceWhy": "Tứ hóa của ba can Mậu · Canh · Nhâm khác nhau giữa các phái. Bản này theo bảng ",
      "sum.varianceWhy2": ", và ghi rõ phương án còn lại thay vì giấu đi.",
      "sum.varianceVan": "Đại vận",
      "sum.bright": "Độ sáng — chỗ hai bảng lệch nhau",
      "sum.brightAt": " tại ",
      "sum.brightIs": " là ",
      "sum.brightAlt": " theo bảng ",
      "sum.brightBut": ", nhưng ",
      "sum.brightWhy": "Lá số này dùng độ sáng VI_THAI_THU_LANG_v1.0 (Vân Đằng Thái Thứ Lang — Tử Vi Đẩu Số Tân Biên) cho cả 14×12 ô, và tứ hóa ZHONGZHOU_WANG_TINGZHI_v1.0 (Trung Châu — Vương Đình Chi). Đây là lai ghép có chủ đích giữa hai bộ quy tắc đã khóa, KHÔNG lấy lẻ ô của bảng này ghép vào bảng kia. Cấp ghi trước là cấp lá số dùng; cấp sau chỉ để đối chiếu. Danh sách chưa phủ hết bảng.",
      "sum.canWord": "can",
      "confirm.linePrefix": "Ngày ",
      "confirm.lineSolar": " (dương lịch), giờ ",
      "confirm.lineGender": ", giới tính ",
      "center.male": "Nam mệnh",
      "center.female": "Nữ mệnh",
      "center.al": " ÂL · ",
      "center.menh": " · Mệnh ",
      "center.hour": "Giờ ",
      "cell.than": "Thân",
      "cell.daiHan": "ĐH",
      "legend.bright": "Độ sáng: M Miếu · V Vượng · Đ Đắc · B Bình hòa · H Hãm",
      "legend.luu": "L. = lưu tinh (sao theo năm xem)",
    },
    en: {
      "doc.title": "Fate Reader — Vietnamese Astrology",
      "hero.lede": "Cast a Tử Vi (Vietnamese astrology) chart from your birth date and time — by voice or keyboard.",
      "voice.label": "Speak your details",
      "voice.hint": "For example: “the 11th of August 1990, 10 in the morning, male”.",
      "voice.unsupported": "This browser does not support voice input — please type your details below.",
      "voice.listening": "Listening… speak now and I'll fill it in for you.",
      "voice.heard": "Heard:",
      "voice.couldNotStart": "Could not start recording. Please try again.",
      "voice.err.notAllowed": "The browser has no microphone permission. Please allow the mic and try again.",
      "voice.err.noSpeech": "I didn't hear any speech. Press the button and speak again.",
      "voice.err.network": "Network error during speech recognition. Check your connection and try again.",
      "voice.err.noMic": "No microphone found. Please check your device.",
      "voice.err.generic": "Recording was interrupted. Please try again.",
      "field.date": "Birth date (solar / Gregorian)",
      "field.hour": "Birth hour",
      "field.gender": "Gender",
      "gender.male": "Male",
      "gender.female": "Female",
      "submit.record": "Save details",
      "confirm.title": "Confirm your details",
      "edit.day": "Day",
      "edit.month": "Month",
      "edit.year": "Year",
      "edit.hour": "Hour",
      "edit.gender": "Gender",
      "confirm.ok": "That's right — cast the chart",
      "confirm.edit": "Edit",
      "confirm.editApply": "Done",
      "confirm.voice": "🎙️ Edit by voice",
      "panel.aspects.title": "Reading by life aspect",
      "panel.aspects.btn": "Show summary",
      "panel.report.title": "Composed report",
      "panel.report.loading": "Building the report…",
      "panel.report.fail": "The new-framework report could not be built.",
      "panel.daivan.title": "Major life periods (đại vận)",
      "panel.daivan.btn": "Show life periods",
      "panel.chat.title": "Chat with the AI",
      "panel.export.title": "Export details",
      "export.intro": "Your normalised birth date, hour and gender — for saving or sharing.",
      "export.copy": "Copy",
      "export.download": "Download",
      "export.copied": "Copied to the clipboard.",
      "export.copyFail": "Couldn't copy — please select and copy manually.",
      "export.saved": "Details file downloaded.",
      "export.heading": "Fate Reader — Birth details",
      "export.gender": "Gender",
      "export.date": "Birth date (solar)",
      "export.hour": "Birth hour",
      "export.lunar": "Lunar date",
      "export.cuc": "Cục & Life – Body palace",
      "panel.share.title": "Share by email",
      "share.intro": "Tick the sections you want to send, then enter the recipient's email.",
      "share.toLabel": "Recipient email",
      "share.toPh": "name@example.com",
      "share.noteLabel": "Message (optional)",
      "share.notePh": "A few words to send along…",
      "share.send": "Send email",
      "share.sending": "Sending…",
      "share.sent": "Emailed to {to}.",
      "share.noSection": "Please pick at least one section to send.",
      "share.badEmail": "That email address is not valid.",
      "share.fail": "The email could not be sent. Please try again.",
      "share.sec.chart": "The chart (image)",
      "share.selectAll": "Select all",
      "share.subject": "Tử Vi chart — {who}",
      "share.emailTitle": "Tử Vi chart",
      "share.emailBirth": "Born",
      "share.emailNote": "Message",
      "share.emailChartNote": "The chart image is attached to this email.",
      "share.emailFrom": "Sent from Fate Reader",
      "panel.pdf.title": "Export as PDF",
      "pdf.intro": "Tick the parts you want in the PDF file, then download it or share it straight into WhatsApp, Slack…",
      "pdf.noteLabel": "A note inside the file (optional)",
      "pdf.notePh": "A few lines printed at the top of the PDF…",
      "pdf.export": "Create PDF file",
      "pdf.making": "Creating the PDF…",
      "pdf.saved": "The PDF has been downloaded.",
      "pdf.noSection": "Please pick at least one section to export.",
      "pdf.fail": "The PDF could not be created. Please try again.",
      "pdf.share": "Share the PDF",
      "pdf.download": "Download",
      "pdf.ready": "The PDF is ready. Tap “Share the PDF” to send the file straight to WhatsApp, Slack, Messages…",
      "pdf.shared": "The PDF was shared.",
      "pdf.shareFail": "The share sheet could not be opened, so the PDF was downloaded instead.",
      "panel.save.title": "Save to your account",
      "save.currentTitle": "Saved chart",
      "save.currentLabel": "Saved name",
      "save.signinHint": "Sign in to save this chart to your account.",
      "save.signin": "Sign in to save",
      "save.nameLabel": "Chart name",
      "save.namePh": "e.g. My chart",
      "save.voice.title": "Name it by voice",
      "save.save": "Save chart",
      "save.saving": "Saving…",
      "save.saved": "Saved to your account.",
      "save.needName": "Please give this chart a name.",
      "save.fail": "Couldn't save. Please try again.",
      "saved.title": "Saved charts",
      "saved.load": "Open",
      "saved.delete": "Delete",
      "saved.deleteConfirm": "Delete this saved chart?",
      "saved.rename": "Rename",
      "saved.renamePrompt": "Enter a new name for this chart:",
      "saved.renameFail": "Couldn't rename the saved chart.",
      "saved.empty": "No charts saved yet.",
      "saved.loadFail": "Couldn't open the saved chart.",
      "saved.filterPh": "Filter charts by name…",
      "saved.filterClear": "Clear filter",
      "saved.noMatch": "No charts match your filter.",
      "saved.pagePrev": "Prev",
      "saved.pageNext": "Next",
      "saved.pageInfo": "Page {page} of {pages}",
      "chat.intro": "Ask anything about your chart — explain a term, a star's name, or what a reading means.",
      "chat.disabled": "AI readings are not enabled on the server right now. The chart above is still complete.",
      "chat.placeholder": "e.g. What does the star Thất Sát mean?",
      "chat.voice.title": "Ask by voice",
      "chat.rec.prep": "Preparing the microphone…",
      "chat.rec.listening": "Recording… press again to stop.",
      "chat.rec.heard": "Heard:",
      "chat.rec.summarizing": "Processing what you said…",
      "chat.rec.updated": "Filled the question in from your voice.",
      "chat.rec.empty": "I didn't hear any speech. Please try again.",
      "chat.rec.error": "Could not process the recording. Please try again.",
      "chat.rec.stopped": "Recording stopped",
      "chat.send": "Send",
      "panel.compare.title": "Compare charts",
      "compare.intro": "Pick a saved chart — your own or someone else's — to see where the two charts are in harmony or in conflict.",
      "compare.signinHint": "Sign in to compare the current chart with your saved charts.",
      "compare.signin": "Sign in",
      "compare.pick": "Chart to compare",
      "compare.groupOwn": "Your charts",
      "compare.groupOthers": "Other people's charts",
      "compare.selfTag": "yours",
      "compare.go": "Compare",
      "compare.comparing": "Comparing…",
      "compare.empty": "No saved chart to compare with yet. Save a chart first.",
      "compare.fail": "Couldn't compare. Please try again.",
      "compare.needPick": "Please choose a chart to compare with.",
      "compare.score": "Compatibility",
      "compare.overall": "Overall",
      "compare.detailTitle": "Detailed interpretation",
      "compare.harmonies": "Points of harmony",
      "compare.conflicts": "Points of conflict",
      "compare.neutral": "Notes",
      "compare.analysis": "AI reading",
      "compare.anon": "an anonymous reader",
      "compare.withWho": "Compared with: ",
      "compare.optNoName": "Untitled chart",
      "restart": "Cast another chart",
      "err.needDate": "Please choose a birth date.",
      "err.castFail": "Could not cast the chart.",
      "err.casting": "Casting your chart…",
      "err.conn": "Connection error. Please try again.",
      "read.loading": "Interpreting…",
      "read.loadingPart": "{done} of {total} sections ready — the rest are still being interpreted…",
      "read.refreshingPart": "Generating again — {done} of {total} sections ready…",
      "read.retryPart": "Retry this part",
      "read.loadingDaiVan": "Interpreting the major life periods…",
      "read.refresh": "Refresh",
      "read.refreshHint": "Generate the reading again instead of reusing the saved one",
      "read.refreshing": "Generating a new reading…",
      "read.loadingDaiVanDetail": "Interpreting this period…",
      "step.queued": "Waiting its turn…",
      "step.aspects": "Reading {names}",
      "step.daivanPeriods": "Working out the major periods",
      "step.daivanPeriod": "Reading major period {names}",
      "step.daivanStory": "Retelling it in plain images",
      "step.detail": "Reading {name} in depth",
      "step.detailPlain": "Writing the plain summary",
      "step.daivanDetailYears": "Reading the years of this period",
      "step.failed": "{label} — not finished",
      "steps.title": "Working on it",
      "daivan.summaryTitle": "Major periods overview",
      "daivan.detailHint": "Tap a period to see its detailed year-by-year reading.",
      "daivan.periodWord": "Period",
      "daivan.ageUnit": "yrs",
      "daivan.palaceWord": "palace",
    "daivan.hoaWord": "Transformations of this period",
    "daivan.canWord": "stem",
      "read.fail": "Could not produce a reading.",
      "read.conn": "Connection error.",
      "read.empty": "No reading available yet.",
      "read.summaryHint": "A summary of every aspect — tap one to read the detailed interpretation.",
      "read.detailShow": "Show details",
      "read.detailHide": "Hide details",
      "read.detailLoading": "Interpreting in depth…",
      "read.detailFail": "Could not produce a detailed reading.",
      "basis.title": "Basis of interpretation & rules applied",
      "basis.show": "Show the basis",
      "basis.hide": "Hide",
      "basis.loading": "Fetching the basis…",
      "basis.fail": "Could not fetch the basis.",
      "basis.rules": "Rules applied",
      "basis.ruleset": "Ruleset",
      "basis.sources": "Source of each module",
      "basis.appliedTo": "Applied to",
      "basis.school": "School choice",
      "basis.exceptions": "Exceptions",
      "basis.allowed": "Conclusions licensed",
      "basis.open": "Combinations with no sourced rule",
      "basis.pipeline": "Processing pipeline",
      "chat.thinking": "…",
      "chat.fail": "Sorry, I couldn't answer that.",
      "sum.solar": "Solar date",
      "sum.lunar": "Lunar date",
      "sum.leap": " (leap)",
      "sum.yearWord": " — year ",
      "sum.cuc": "Cục & Life – Body palace",
      "sum.cucBody1": ". Life palace in ",
      "sum.cucBody2": ", Body palace in ",
      "sum.nguhanh": "Five elements",
      "sum.thapThan": "Ten Gods",
      "sum.nhatChu": "Day master",
      "sum.nguyetLenh": "Month command",
      "sum.thongCan": "Root",
      "sum.monthLifts": "lifts the day master",
      "sum.monthNoLift": "does not lift the day master",
      "sum.rootFirm": "firm root",
      "sum.rootSome": "rooted, but not strongly",
      "sum.rootNone": "no root in the four branches",
      "sum.nguhanhNote": "The counts are an inventory; the Ten Gods column is each element's relation to the day master — the reading is written from that column.",
      "sum.strength": "Strength",
      "sum.strengthNote": "The counts above do NOT decide strength. Each verdict below comes from the ruleset named underneath and weighs three gates: season (month branch), root (hidden stems), stems (heavenly stems).",
      "sum.strengthRule": "Rule",
      "sum.strengthSeason": "Seasonal state",
      "sum.strengthCount": "count (for reference)",
      "sum.gatePass": "met",
      "sum.gateFail": "not met",
      "sum.banMenh": "Fated element",
      "sum.tuTru": "Four Pillars (bát tự)",
      "sum.tuTruNote": "The five-element balance above is tallied from these pillars.",
      "sum.personality": "Key personality traits",
      "sum.chuSao": "Bone weight & master stars",
      "sum.canLuong": "Bone weight",
      "sum.menhChu": "Life master",
      "sum.thanChu": "Body master",
      "sum.laiNhan": "Origin palace",
      "sum.namXem": "Viewing year",
      "sum.tuoi": " yrs",
      "sum.method": "Method & version",
      "sum.prov": "Basis and data coverage",
      "sum.provYears": "years",
      "sum.provRule": "Only a year with a fully cast annual chart may be read as a complete annual conclusion. The rest are read from the year pillar and the decade board, and are not ranked against each other.",
      "sum.variance": "Where the schools disagree",
      "sum.varianceHere": " placed on ",
      "sum.varianceAlt": "; the ",
      "sum.varianceAlt2": " table places it on ",
      "sum.varianceSame": " Both candidates fall in the same palace here, so the choice changes nothing.",
      // See the Vietnamese pair above: the co-location is the fact, the cushioning was a verdict no
      // named rule licenses, and the reading a few pages later reported exactly that.
      "sum.varianceKhoa": " In this table the Transformation of Status shares a palace with the Transformation of Obstruction. That co-location is a fact about placement, not a verdict: this ruleset has no named rule for the pair, so the two are read as separate layers.",
      "sum.varianceKhoaAlt": " In the other table it is the Transformation of Status that would share a palace with the Transformation of Obstruction; in the table used here it does not. That is a difference of placement only — this ruleset has no named rule for the pair.",
      "sum.varianceWhy": "The Tứ Hóa of three stems — Mậu · Canh · Nhâm — differ between schools. This chart follows the ",
      "sum.varianceWhy2": " table and names the other reading rather than hiding it.",
      "sum.varianceVan": "Major period",
      "sum.bright": "Brightness — where the two tables differ",
      "sum.brightAt": " in ",
      "sum.brightIs": " is ",
      "sum.brightAlt": " by the ",
      "sum.brightBut": " table, but ",
      "sum.brightWhy": "This chart uses brightness VI_THAI_THU_LANG_v1.0 (Vân Đằng Thái Thứ Lang — Tử Vi Đẩu Số Tân Biên) for all 14×12 cells, with tứ hóa ZHONGZHOU_WANG_TINGZHI_v1.0 (Trung Châu — Vương Đình Chi). A deliberate hybrid of two pinned rulesets — no single cell is ever borrowed from the other table. The first grade is the one this chart uses; the second is for comparison only. The list does not cover the whole table.",
      "sum.canWord": "stem",
      "confirm.linePrefix": "Date ",
      "confirm.lineSolar": " (solar), hour ",
      "confirm.lineGender": ", gender ",
      "center.male": "Male chart",
      "center.female": "Female chart",
      "center.al": " lunar · ",
      "center.menh": " · Life ",
      "center.hour": "Hour ",
      "cell.than": "Body",
      "cell.daiHan": "MP",
      "legend.bright": "Brightness: M Exalted · V Prosperous · Đ Favorable · B Neutral · H Fallen",
      "legend.luu": "L. = annual star (for the viewing year)",
    },
  };

  function t(key) {
    var table = STR[lang] || STR.vi;
    if (key in table) return table[key];
    return (STR.vi[key] !== undefined) ? STR.vi[key] : key;
  }

  // Translate a *chart data* string (a star / palace / branch name, or a highlight sentence) to
  // English using the map fetched from /api/translate. In Vietnamese, or when a term has no
  // translation yet, the original Vietnamese is returned unchanged.
  function tx(text) {
    if (lang !== "en" || !text) return text;
    var mapped = state.tr[text];
    return (typeof mapped === "string" && mapped) ? mapped : text;
  }

  // Fetch the English translation of the current chart's Vietnamese strings, then run `cb`. A no-op
  // (empty map) in Vietnamese or without a chart. Failures degrade silently to the Vietnamese chart.
  function fetchTranslations(cb) {
    if (lang !== "en" || !state.chart) {
      state.tr = {};
      if (cb) cb();
      return;
    }
    postJSON("/api/translate", { chart: state.chart, lang: lang }).then(function (res) {
      state.tr = (res.ok && res.data && res.data.translations) ? res.data.translations : {};
      if (cb) cb();
    }).catch(function () { state.tr = {}; if (cb) cb(); });
  }

  function applyI18n() {
    document.title = t("doc.title");
    var root = document.documentElement;
    if (root) root.setAttribute("lang", lang);
    var i, els;
    els = document.querySelectorAll("[data-i18n]");
    for (i = 0; i < els.length; i++) els[i].textContent = t(els[i].getAttribute("data-i18n"));
    els = document.querySelectorAll("[data-i18n-ph]");
    for (i = 0; i < els.length; i++) els[i].setAttribute("placeholder", t(els[i].getAttribute("data-i18n-ph")));
    els = document.querySelectorAll("[data-i18n-title]");
    for (i = 0; i < els.length; i++) els[i].setAttribute("title", t(els[i].getAttribute("data-i18n-title")));

    var group = $("fr-lang");
    if (group) {
      var btns = group.querySelectorAll(".fr-lang-btn");
      for (i = 0; i < btns.length; i++) {
        var active = btns[i].getAttribute("data-lang") === lang;
        btns[i].classList.toggle("is-active", active);
        btns[i].setAttribute("aria-pressed", active ? "true" : "false");
      }
    }
    if (!SR) {
      var hint = $("fr-voice-hint");
      if (hint) hint.textContent = t("voice.unsupported");
    }
  }

  function setLang(next) {
    if (next !== "vi" && next !== "en") return;
    if (next === lang) return;
    lang = next;
    try { window.localStorage.setItem(LANG_KEY, lang); } catch (e) { /* ignore */ }
    applyI18n();
    // The hour dropdowns hold language-specific labels — repopulate them, keeping the selection.
    if ($("fr-hour")) populateHours($("fr-hour"));
    if ($("fr-edit-hour")) populateHours($("fr-edit-hour"));
    // The edit month dropdown likewise carries localized labels (English month names / Vietnamese
    // numbers) over numeric values — repopulate it too so a switch relabels without losing the pick.
    if ($("fr-edit-month")) populateMonths($("fr-edit-month"));
    // Re-render whatever dynamic view is on screen so it matches the new language.
    if (state.birth && !$("fr-step-confirm").hidden) renderConfirm();
    if (state.chart && !$("fr-step-chart").hidden) {
      // renderChart() clears the readings and resets progress; for a saved chart, snapshot the
      // sections the reader had opened and replay them in the new language so they keep their place
      // regardless of whether they were reading in Vietnamese or English.
      var resume = (state.loadedSavedId && state.progress) ? {
        aspectsLoaded: state.progress.aspectsLoaded,
        daiVanLoaded: state.progress.daiVanLoaded,
        aspects: state.progress.aspects.slice(),
        periods: state.progress.periods.slice(),
      } : null;
      renderChart();
      if (resume) restoreProgress(resume);
    }
    renderSaved();
    updateSaveUI();
    toggleAiControls();
    // A comparison already on screen is backend-generated text (deterministic points, verdict and
    // the AI reading), so relabelling static chrome can't switch it — recompute it in the new
    // language instead, keeping the whole comparison consistent with the toggle.
    refreshCompareLanguage();
    // Re-render the export preview so it matches the new language (the export box was displaying
    // in the old language, causing downloads and emails to mismatch the on-screen preview).
    renderExport();
  }

  // --- Small helpers -----------------------------------------------------

  var HOURS_BY_LANG = {
    vi: [
      "Tý (23–1h)", "Sửu (1–3h)", "Dần (3–5h)", "Mão (5–7h)",
      "Thìn (7–9h)", "Tỵ (9–11h)", "Ngọ (11–13h)", "Mùi (13–15h)",
      "Thân (15–17h)", "Dậu (17–19h)", "Tuất (19–21h)", "Hợi (21–23h)",
    ],
    en: [
      "Rat (23:00–01:00)", "Ox (01:00–03:00)", "Tiger (03:00–05:00)", "Cat (05:00–07:00)",
      "Dragon (07:00–09:00)", "Snake (09:00–11:00)", "Horse (11:00–13:00)", "Goat (13:00–15:00)",
      "Monkey (15:00–17:00)", "Rooster (17:00–19:00)", "Dog (19:00–21:00)", "Pig (21:00–23:00)",
    ],
  };
  function hoursTable() { return HOURS_BY_LANG[lang] || HOURS_BY_LANG.vi; }
  // Month labels per language. Vietnamese keeps the bare number (as the rest of the UI does);
  // English shows the month name so a reader edits by name — but the option *value* is always the
  // numeric month, so whatever the user picks is normalised into the same `month` metadata field
  // the Vietnamese version uses.
  var MONTHS_BY_LANG = {
    vi: ["1", "2", "3", "4", "5", "6", "7", "8", "9", "10", "11", "12"],
    en: ["January", "February", "March", "April", "May", "June",
      "July", "August", "September", "October", "November", "December"],
  };
  function monthsTable() { return MONTHS_BY_LANG[lang] || MONTHS_BY_LANG.vi; }
  // Grid placement of each branch on the traditional 4×4 địa bàn (col/row, 1-indexed).
  var GRID = {
    5: [1, 1], 6: [2, 1], 7: [3, 1], 8: [4, 1],
    9: [4, 2], 10: [4, 3], 11: [4, 4],
    0: [3, 4], 1: [2, 4], 2: [1, 4],
    3: [1, 3], 4: [1, 2],
  };

  function show(step) {
    ["input", "confirm", "chart"].forEach(function (name) {
      var el = $("fr-step-" + name);
      if (el) el.hidden = name !== step;
    });
    updateSaveUI();
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  function postJSON(path, body, opts) {
    opts = opts || {};
    var timeoutMs = opts.timeoutMs || 20000;
    // Fail a hung request fast instead of leaving the user staring at a spinner: the
    // app runs on a single worker, so a chart POST can queue behind a slow AI call.
    var ctrl = (typeof AbortController !== "undefined") ? new AbortController() : null;
    var timer = ctrl ? setTimeout(function () { ctrl.abort(); }, timeoutMs) : null;
    var clear = function () { if (timer) { clearTimeout(timer); timer = null; } };
    return fetch(BASE + path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      signal: ctrl ? ctrl.signal : undefined,
    }).then(function (r) {
      // Tolerate a non-JSON body (e.g. a proxy 502/504 HTML page): a real HTTP status
      // must never become an unhandled rejection that surfaces as "connection error".
      return r.text().then(function (raw) {
        var data = {};
        if (raw) { try { data = JSON.parse(raw); } catch (e) { data = {}; } }
        clear();
        return { ok: r.ok, status: r.status, data: data };
      });
    }, function (e) { clear(); throw e; });
  }

  // --- Scheduling AI requests -------------------------------------------------
  //
  // Every reading is a 2-40s call to one shared model deployment, and the page can easily want six
  // at once: restoring a saved chart re-opens the summaries, the đại vận overview and every section
  // the reader had expanded, all in the same tick. Fired together they queue behind each other on
  // the server, out-run the model's rate limit and come back as errors — which is exactly the
  // "load nhiều quá rồi bị lỗi" the reader reported, and it lands on the *whole* screen at once.
  //
  // So no AI call is made directly: they are enqueued here and run at most AI_CONCURRENCY at a time,
  // highest priority first. A tap the reader is watching (expanding a card) outranks a background
  // restore, so the thing being looked at is always the thing being fetched.
  var AI_CONCURRENCY = 2;
  var aiQueue = [];
  var aiRunning = 0;
  var aiSeq = 0;

  // priority: bigger runs first. 0 = background/restore, 10 = the panel the reader just asked for,
  // 20 = a card they are watching open right now.
  //
  // `onStart` fires when the job actually leaves the queue. It is what lets a steps list say
  // "waiting its turn" and mean it: with AI_CONCURRENCY at 2 and a panel asking for five parts, a
  // step can sit queued for a minute, and a spinner that claims it is being written the whole time
  // is simply lying to the reader.
  function aiSchedule(run, priority, onStart) {
    return new Promise(function (resolve, reject) {
      aiQueue.push({
        run: run,
        priority: priority || 0,
        seq: aiSeq++,
        onStart: onStart,
        resolve: resolve,
        reject: reject,
      });
      aiPump();
    });
  }

  function aiPump() {
    while (aiRunning < AI_CONCURRENCY && aiQueue.length) {
      // Highest priority, then oldest — a stable order, so nothing can be starved by later work.
      var best = 0;
      for (var i = 1; i < aiQueue.length; i++) {
        if (aiQueue[i].priority > aiQueue[best].priority ||
          (aiQueue[i].priority === aiQueue[best].priority && aiQueue[i].seq < aiQueue[best].seq)) best = i;
      }
      var job = aiQueue.splice(best, 1)[0];
      aiRunning++;
      var done = function () { aiRunning--; aiPump(); };
      // A broken listener must not cost the job it was watching, nor wedge the pump.
      if (job.onStart) { try { job.onStart(); } catch (e) { /* not worth a reading */ } }
      try {
        Promise.resolve(job.run()).then(function (v) { done(); job.resolve(v); },
          function (e) { done(); job.reject(e); });
      } catch (e) { done(); job.reject(e); }
    }
  }

  // A scheduled POST that also retries once when the *connection* failed (an abort on timeout, a
  // dropped socket, or a 502/503/504 from a busy backend). A reading is idempotent and cached
  // server-side, so a second attempt is cheap and usually succeeds — far better than showing a
  // reader "Lỗi kết nối" for a blip.
  function aiPost(path, body, opts) {
    opts = opts || {};
    var attempts = opts.retries === undefined ? 1 : opts.retries;
    var attempt = function (left) {
      return postJSON(path, body, opts).then(function (res) {
        if (!res.ok && left > 0 && (res.status === 502 || res.status === 503 || res.status === 504)) {
          return delay(1500).then(function () { return attempt(left - 1); });
        }
        return res;
      }, function (err) {
        if (left > 0) return delay(1500).then(function () { return attempt(left - 1); });
        throw err;
      });
    };
    return aiSchedule(function () { return attempt(attempts); }, opts.priority, opts.onStart);
  }

  function delay(ms) {
    return new Promise(function (resolve) { setTimeout(resolve, ms); });
  }

  // Keep async actions visibly in progress and prevent duplicate submissions. The English label is
  // intentional: it remains understandable while the requested work is running in either UI language.
  function setButtonLoading(btn, busy, label) {
    if (!btn) return;
    if (busy) {
      if (!btn.dataset.frIdleLabel) btn.dataset.frIdleLabel = btn.textContent;
      btn.disabled = true;
      btn.setAttribute("aria-busy", "true");
      btn.classList.add("fr-btn-loading");
      btn.textContent = label || "Loading…";
      return;
    }
    btn.disabled = false;
    btn.removeAttribute("aria-busy");
    btn.classList.remove("fr-btn-loading");
    if (btn.dataset.frIdleLabel) {
      btn.textContent = btn.dataset.frIdleLabel;
      delete btn.dataset.frIdleLabel;
    }
  }

  function pad(n) { return String(n).padStart(2, "0"); }

  function genderLabel(g) {
    return g === "nam" ? t("gender.male") : t("gender.female");
  }

  // --- Voice recognition -------------------------------------------------

  var SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  var activeRec = null; // only one recognition at a time

  function setStatus(el, msg, isError) {
    if (!el) return;
    el.textContent = msg;
    el.hidden = false;
    el.classList.toggle("fr-voice-status-error", !!isError);
  }

  function clearStatus(el) {
    if (!el) return;
    el.hidden = true;
    el.textContent = "";
    el.classList.remove("fr-voice-status-error");
    el.classList.remove("fr-recording");
  }

  function voiceErrorMsg(code) {
    switch (code) {
      case "not-allowed":
      case "service-not-allowed":
        return t("voice.err.notAllowed");
      case "no-speech":
        return t("voice.err.noSpeech");
      case "network":
        return t("voice.err.network");
      case "audio-capture":
        return t("voice.err.noMic");
      default:
        return t("voice.err.generic");
    }
  }

  // Start recognition, giving immediate feedback. Toggles off if already listening.
  // btn: the pressed button (gets aria-pressed); statusEl: where to show status; onResult(text).
  function startVoice(btn, statusEl, onResult) {
    if (!SR) { setStatus(statusEl, t("voice.unsupported"), true); return; }
    if (activeRec) { // pressing again stops the current session
      try { activeRec.stop(); } catch (e) { /* ignore */ }
      return;
    }
    var rec;
    try { rec = new SR(); } catch (e) { setStatus(statusEl, t("voice.couldNotStart"), true); return; }
    rec.lang = lang === "en" ? "en-US" : "vi-VN";
    rec.interimResults = false;
    rec.maxAlternatives = 1;
    activeRec = rec;
    if (btn) btn.setAttribute("aria-pressed", "true");
    setStatus(statusEl, t("voice.listening"), false);
    if (statusEl) statusEl.classList.add("fr-recording"); // blinking "recording" indicator

    rec.onresult = function (e) {
      var text = (e.results[0] && e.results[0][0] && e.results[0][0].transcript) || "";
      setStatus(statusEl, t("voice.heard") + " “" + text + "”", false);
      try { onResult(text); } catch (err) { /* ignore handler errors */ }
    };
    rec.onerror = function (e) {
      setStatus(statusEl, voiceErrorMsg(e && e.error), true);
    };
    rec.onend = function () {
      if (btn) btn.setAttribute("aria-pressed", "false");
      if (statusEl) statusEl.classList.remove("fr-recording");
      if (activeRec === rec) activeRec = null;
    };
    try {
      rec.start();
    } catch (err) {
      activeRec = null;
      if (btn) btn.setAttribute("aria-pressed", "false");
      if (statusEl) statusEl.classList.remove("fr-recording");
      setStatus(statusEl, t("voice.couldNotStart"), true);
    }
  }

  // --- Azure Speech dictation for the chat ("Đối thoại với AI") -----------
  // MasterBuilder's reliable recording pattern, ported here to fix the chat's unreliable
  // browser-only recognition: continuous recognition in the browser with a short-lived Azure Speech
  // token (auto-detecting Vietnamese and English), then the raw transcript is handed to the server's
  // LLM, which tidies it into one clear question that is dropped into the chat box.
  //
  // The Azure Speech token lives ~10 minutes and is minted when listening starts; a long or slow
  // dictation would outlive it, so we re-mint well inside that window and hand the live recognizer
  // the fresh token. The classic SDK bundle is vendored and loaded on demand as window.SpeechSDK.
  var TOKEN_REFRESH_MS = 4 * 60 * 1000; // comfortably inside the 10-min token lifetime

  var azTalk = {
    sdk: null,
    recognizer: null,
    listening: false,
    busy: false,
    chunks: [],
    langCounts: {},
    refreshTimer: null,
  };

  function azStopTokenRefresh() {
    if (azTalk.refreshTimer) { clearInterval(azTalk.refreshTimer); azTalk.refreshTimer = null; }
  }

  function azStartTokenRefresh(recognizer) {
    azStopTokenRefresh();
    azTalk.refreshTimer = setInterval(function () {
      if (azTalk.recognizer !== recognizer) { azStopTokenRefresh(); return; }
      fetch(BASE + "/speech/token", { method: "POST", credentials: "same-origin" })
        .then(function (r) { return r.ok ? r.json() : null; })
        .then(function (body) {
          if (body && body.token && azTalk.recognizer === recognizer) {
            recognizer.authorizationToken = body.token;
          }
        })
        .catch(function () { /* transient; the still-valid token carries us to the next tick */ });
    }, TOKEN_REFRESH_MS);
  }

  function azLoadSdk() {
    if (azTalk.sdk) return Promise.resolve(azTalk.sdk);
    if (window.SpeechSDK) { azTalk.sdk = window.SpeechSDK; return Promise.resolve(azTalk.sdk); }
    var url = state.speechSdkUrl;
    if (!url) return Promise.reject(new Error("Speech SDK URL is missing."));
    return new Promise(function (resolve, reject) {
      var existing = document.querySelector('script[data-fr-speech-sdk="1"]');
      if (existing) {
        existing.addEventListener("load", function () {
          window.SpeechSDK ? resolve(window.SpeechSDK) : reject(new Error("Speech SDK failed to initialise."));
        });
        existing.addEventListener("error", function () { reject(new Error("Failed to load the Speech SDK.")); });
        if (window.SpeechSDK) resolve(window.SpeechSDK);
        return;
      }
      var script = document.createElement("script");
      script.src = url;
      script.async = true;
      script.setAttribute("data-fr-speech-sdk", "1");
      script.onload = function () {
        window.SpeechSDK ? resolve(window.SpeechSDK) : reject(new Error("Speech SDK failed to initialise."));
      };
      script.onerror = function () { reject(new Error("Failed to load the Speech SDK.")); };
      document.head.appendChild(script);
    }).then(function (sdk) { azTalk.sdk = sdk; return sdk; });
  }

  function azSetListening(btn, listening) {
    azTalk.listening = listening;
    if (btn) btn.setAttribute("aria-pressed", listening ? "true" : "false");
  }

  function azStartListening(btn, statusEl) {
    if (azTalk.busy) return;
    azTalk.busy = true;
    setStatus(statusEl, t("chat.rec.prep"), false);
    fetch(BASE + "/speech/token", { method: "POST", credentials: "same-origin" })
      .then(function (r) { return r.json().then(function (b) { return { ok: r.ok, body: b }; }); })
      .then(function (res) {
        if (!res.ok || !res.body || !res.body.token) {
          throw new Error((res.body && res.body.message) || t("chat.rec.error"));
        }
        return azLoadSdk().then(function (sdk) { return { sdk: sdk, tok: res.body }; });
      })
      .then(function (ctx) {
        var sdk = ctx.sdk;
        var config = sdk.SpeechConfig.fromAuthorizationToken(ctx.tok.token, ctx.tok.region);
        // Recognise Vietnamese and English automatically, and let the speaker switch mid-dictation.
        config.setProperty(sdk.PropertyId.SpeechServiceConnection_LanguageIdMode, "Continuous");
        var autoDetect = sdk.AutoDetectSourceLanguageConfig.fromLanguages(["vi-VN", "en-US"]);
        var audio = sdk.AudioConfig.fromDefaultMicrophoneInput();
        var recognizer = sdk.SpeechRecognizer.FromConfig(config, autoDetect, audio);

        azTalk.chunks = [];
        azTalk.langCounts = {};
        recognizer.recognized = function (_s, e) {
          if (e.result && e.result.reason === sdk.ResultReason.RecognizedSpeech && e.result.text) {
            azTalk.chunks.push(e.result.text);
            try {
              var detected = sdk.AutoDetectSourceLanguageResult.fromResult(e.result);
              var code = detected && detected.language ? detected.language : "";
              if (code) {
                var weight = e.result.text.length || 1;
                azTalk.langCounts[code] = (azTalk.langCounts[code] || 0) + weight;
              }
            } catch (_e) { /* language identification is best-effort */ }
            setStatus(statusEl, t("chat.rec.heard") + " “" + azTalk.chunks.join(" ").slice(-80) + "”", false);
          }
        };
        recognizer.canceled = function (_s, e) {
          azStopTokenRefresh();
          setStatus(statusEl, t("chat.rec.stopped") + (e && e.errorDetails ? ": " + e.errorDetails : "."), true);
          if (statusEl) statusEl.classList.remove("fr-recording");
        };

        recognizer.startContinuousRecognitionAsync(function () {
          azTalk.recognizer = recognizer;
          azStartTokenRefresh(recognizer);
          azSetListening(btn, true);
          setStatus(statusEl, t("chat.rec.listening"), false);
          if (statusEl) statusEl.classList.add("fr-recording");
          azTalk.busy = false;
        }, function (err) {
          setStatus(statusEl, t("voice.couldNotStart") + " " + err, true);
          azTalk.busy = false;
        });
      })
      .catch(function (err) {
        setStatus(statusEl, (err && err.message) ? err.message : t("chat.rec.error"), true);
        azTalk.busy = false;
      });
  }

  function azStopRecognition() {
    azStopTokenRefresh();
    return new Promise(function (resolve) {
      var recognizer = azTalk.recognizer;
      if (!recognizer) { resolve(); return; }
      recognizer.stopContinuousRecognitionAsync(function () {
        try { recognizer.close(); } catch (_e) { /* already closed */ }
        azTalk.recognizer = null;
        resolve();
      }, function () { azTalk.recognizer = null; resolve(); });
    });
  }

  // Stop listening, then hand the transcript to the LLM to tidy into one clear question, which is
  // dropped into the chat box (targetInput).
  function azStopAndSummarize(btn, statusEl, targetInput) {
    if (azTalk.busy) return;
    azTalk.busy = true;
    azSetListening(btn, false);
    if (statusEl) statusEl.classList.remove("fr-recording");
    azStopRecognition().then(function () {
      var transcript = azTalk.chunks.join(" ").trim();
      azTalk.chunks = [];
      var detectedLang = "";
      var bestWeight = -1;
      Object.keys(azTalk.langCounts).forEach(function (code) {
        if (azTalk.langCounts[code] > bestWeight) { bestWeight = azTalk.langCounts[code]; detectedLang = code; }
      });
      azTalk.langCounts = {};
      var voiceLang = /^vi/i.test(detectedLang) ? "vi" : (detectedLang ? "en" : lang);
      if (!transcript) {
        setStatus(statusEl, t("chat.rec.empty"), true);
        azTalk.busy = false;
        return;
      }
      setStatus(statusEl, t("chat.rec.summarizing"), false);
      postJSON("/api/voice", { transcript: transcript, lang: voiceLang }).then(function (res) {
        if (res.ok && res.data && res.data.text) {
          if (targetInput) { targetInput.value = res.data.text; targetInput.focus(); }
          setStatus(statusEl, t("chat.rec.updated"), false);
        } else {
          // Fall back to the raw transcript so the dictation is never lost when the LLM is down.
          if (targetInput) { targetInput.value = transcript; targetInput.focus(); }
          var msg = (res.data && res.data.message) || t("chat.rec.error");
          setStatus(statusEl, msg, true);
        }
        azTalk.busy = false;
      }).catch(function () {
        if (targetInput) { targetInput.value = transcript; targetInput.focus(); }
        setStatus(statusEl, t("chat.rec.error"), true);
        azTalk.busy = false;
      });
    });
  }

  // The chat mic's click handler: Azure recording when available (config.voice), else the browser's
  // one-shot recogniser as a progressive fallback.
  function toggleChatVoice(btn, statusEl, targetInput) {
    if (azTalk.listening) { azStopAndSummarize(btn, statusEl, targetInput); }
    else { azStartListening(btn, statusEl); }
  }


  var WORD_NUM = {
    "một": 1, "hai": 2, "ba": 3, "bốn": 4, "tư": 4, "năm": 5, "sáu": 6, "bảy": 7,
    "bẩy": 7, "tám": 8, "chín": 9, "mười": 10, "mười một": 11, "mười hai": 12,
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
    "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
  };

  // Keywords per field, per language. Ordinals like "11th" are handled by stripping the suffix.
  var SPEECH_KW = {
    vi: { day: "ngày", month: "tháng", year: "năm", hour: "giờ" },
    en: { day: "(?:day|date)", month: "month", year: "year", hour: "(?:hour|at)" },
  };
  var EN_MONTHS = {
    january: 1, february: 2, march: 3, april: 4, may: 5, june: 6,
    july: 7, august: 8, september: 9, october: 10, november: 11, december: 12,
  };

  function grabNumber(text, keyword) {
    var re = new RegExp(keyword + "\\s*(?:là|:|is|=)?\\s*([0-9]{1,4})", "i");
    var m = text.match(re);
    if (m) return parseInt(m[1], 10);
    var wre = new RegExp(keyword + "\\s+([a-zàáâãèéêìíòóôõùúýăđĩũơưạảấầẩẫậắằẳẵặẹẻẽếềể ễệỉịọỏốồổỗộớờởỡợụủứừửữựỳỵỷỹ]+)", "i");
    var wm = text.match(wre);
    if (wm) {
      var word = wm[1].trim().toLowerCase();
      for (var key in WORD_NUM) {
        if (word.indexOf(key) === 0) return WORD_NUM[key];
      }
    }
    return null;
  }

  // Extract the birth hour from a transcript. The number-first form is the natural spoken order
  // and, crucially, in Vietnamese it is unambiguous: in "10 giờ 30" the hour is the number
  // *before* giờ — the number *after* it is minutes ("10 giờ30 sáng" = 10:30 am). So try
  // number-first before falling back to grabNumber's keyword-first form ("giờ 10", "at 10"),
  // otherwise the minutes get mistaken for the hour. The 1–2 digit number is anchored to a
  // whole token (preceded by start/space) so a 4-digit year like "1990 giờ" is never read as an
  // hour of 90.
  function grabHour(text) {
    var kw = SPEECH_KW[lang] || SPEECH_KW.vi;
    // Clock time written with a separator and explicit minutes: "10.30", "10:30", "10h30" — the
    // hour is the part before the separator (minutes don't change the 2-hour branch). The minute
    // group is constrained to 00–59 so a date like "10.1987" can't be read as a time.
    var cm = text.match(/(?:^|\s)([0-9]{1,2})\s*[:.h]\s*[0-5][0-9]\b/i);
    if (cm) return parseInt(cm[1], 10);
    // Digits before an hour word: "10 giờ", "10 giờ30", "10h", "10 o'clock", "10 hours".
    var dm = text.match(/(?:^|\s)([0-9]{1,2})\s*(?:giờ|gio|giơ|h\b|hours?\b|o'?clock)/i);
    if (dm) return parseInt(dm[1], 10);
    // Spelled-out number before an hour word: "mười giờ", "ten o'clock".
    var wm = text.match(/([a-zà-ỹ]+)\s+(?:giờ|hours?|o'?clock)/i);
    if (wm) {
      var w = wm[1].trim().toLowerCase();
      for (var k in WORD_NUM) {
        if (w.indexOf(k) === 0) return WORD_NUM[k];
      }
    }
    // Keyword-first ("giờ 10", "at 10", "hour 10") when no number preceded the keyword.
    return grabNumber(text, kw.hour);
  }

  // Natural English dates carry no field keywords: a speaker says "May 6, 1987" or "6 May 1987",
  // never "day 6 ... year 1987". The Vietnamese path works off "ngày/tháng/năm", so the keyword
  // grab alone leaves the English day and year unset (only the month name is recognised) and they
  // silently fall back to today's date. Parse the spoken English forms explicitly instead: a
  // numeric M/D/Y, or a month name with the day/year adjacent to it. The day is anchored to the
  // month name so an unrelated number like a clock time ("at 10:30") can never be read as the day.
  function parseEnglishDate(text) {
    var out = {};
    // Numeric date, US month/day/year order: "5/6/1987", "5-6-1987", "5.6.1987".
    var num = text.match(/(?:^|\s)([0-9]{1,2})[\/\-.]([0-9]{1,2})[\/\-.]((?:19|20)[0-9]{2})(?:\s|$)/);
    if (num) {
      out.month = parseInt(num[1], 10);
      out.day = parseInt(num[2], 10);
      out.year = parseInt(num[3], 10);
      return out;
    }
    // Month name plus the day beside it, in either order ("may 6", "6 may", "6 of may").
    var monthName = null, monthIdx = -1;
    for (var name in EN_MONTHS) {
      var idx = text.indexOf(name);
      if (idx !== -1) { out.month = EN_MONTHS[name]; monthName = name; monthIdx = idx; break; }
    }
    if (monthName) {
      var after = text.slice(monthIdx + monthName.length).match(/^\s+([0-9]{1,2})\b/);
      if (after && +after[1] >= 1 && +after[1] <= 31) {
        out.day = parseInt(after[1], 10);
      } else {
        var before = text.slice(0, monthIdx).match(/([0-9]{1,2})\s+(?:of\s+)?$/);
        if (before && +before[1] >= 1 && +before[1] <= 31) out.day = parseInt(before[1], 10);
      }
    }
    // Year: the first standalone 19xx/20xx anywhere in the sentence.
    var ym = text.match(/(?:^|\s)((?:19|20)[0-9]{2})(?:\s|$)/);
    if (ym) out.year = parseInt(ym[1], 10);
    return out;
  }

  function parseSpeech(raw) {
    // Normalise: lower-case, drop commas, strip ordinal suffixes ("11th" -> "11").
    var text = " " + raw.toLowerCase().replace(/,/g, " ").replace(/(\d+)(st|nd|rd|th)\b/g, "$1") + " ";
    var kw = SPEECH_KW[lang] || SPEECH_KW.vi;
    var out = {};
    var day = grabNumber(text, kw.day);
    var month = grabNumber(text, kw.month);
    var year = grabNumber(text, kw.year);
    var hour = grabHour(text);

    // English month names ("august").
    if (month == null && lang === "en") {
      for (var name in EN_MONTHS) {
        if (text.indexOf(name) !== -1) { month = EN_MONTHS[name]; break; }
      }
    }

    // Fill the fields spoken English leaves without a keyword (day and year, and the numeric form).
    if (lang === "en") {
      var ed = parseEnglishDate(text);
      if (day == null && ed.day != null) day = ed.day;
      if (month == null && ed.month != null) month = ed.month;
      if (year == null && ed.year != null) year = ed.year;
    }
    if (day) out.day = day;
    if (month) out.month = month;
    if (year && year > 100) out.year = year;
    if (hour != null) {
      var pm = /chiều|tối|đêm|khuya|\bpm\b|afternoon|evening|night/.test(text);
      if (pm && hour < 12) hour += 12;
      if (/\bam\b|morning|sáng/.test(text) && hour === 12) hour = 0;
      out.hour = hour % 24;
    }
    // \b relies on ASCII word chars, so a trailing diacritic (the "ữ" in "nữ") breaks a naive
    // \bnữ\b and female was never detected — match the Vietnamese words on whitespace instead.
    if (/(?:^|\s)(?:nữ|gái|con gái)(?:\s|$)/.test(text) || /\bfemale\b|\bwoman\b|\bgirl\b/.test(text)) out.gender = "nữ";
    else if (/(?:^|\s)(?:nam|trai|con trai)(?:\s|$)/.test(text) || /\bmale\b|\bman\b|\bboy\b/.test(text)) out.gender = "nam";
    return out;
  }

  // --- Step 1: input -----------------------------------------------------

  function populateHours(select) {
    var prev = select.value;
    select.innerHTML = "";
    hoursTable().forEach(function (label, i) {
      var opt = document.createElement("option");
      opt.value = String(i);
      opt.textContent = label;
      select.appendChild(opt);
    });
    if (prev !== "") select.value = prev;
  }

  // The month select carries language-specific labels (English month names, Vietnamese numbers)
  // while its option values stay the numeric month, so an edit made through the English interface
  // is translated/normalised straight into the numeric `month` metadata field. Mirrors
  // populateHours: repopulate on a language switch while preserving the current selection.
  function populateMonths(select) {
    var prev = select.value;
    select.innerHTML = "";
    monthsTable().forEach(function (label, i) {
      var opt = document.createElement("option");
      opt.value = String(i + 1);
      opt.textContent = label;
      select.appendChild(opt);
    });
    if (prev !== "") select.value = prev;
  }

  function initInput() {
    populateHours($("fr-hour"));

    var voiceBtn = $("fr-voice-btn");
    var statusEl = $("fr-voice-status");
    if (!SR) {
      voiceBtn.hidden = true;
      $("fr-voice-hint").textContent = t("voice.unsupported");
    }
    voiceBtn.addEventListener("click", function () {
      var tr = $("fr-voice-transcript");
      startVoice(voiceBtn, statusEl, function (text) {
        tr.hidden = false;
        tr.textContent = "“" + text + "”";
        applyParsedToInput(parseSpeech(text));
      });
    });

    $("fr-submit").addEventListener("click", submitInput);
  }

  function applyParsedToInput(p) {
    var dateEl = $("fr-date");
    var cur = dateEl.value ? dateEl.value.split("-") : ["", "", ""];
    var y = p.year || parseInt(cur[0], 10) || null;
    var m = p.month || parseInt(cur[1], 10) || null;
    var d = p.day || parseInt(cur[2], 10) || null;
    if (y && m && d) {
      dateEl.value = y + "-" + pad(m) + "-" + pad(d);
    }
    if (p.hour != null) $("fr-hour").value = String(hourToBranch(p.hour));
    if (p.gender) $("fr-gender").value = p.gender;
  }

  function hourToBranch(h) {
    return Math.floor((h + 1) / 2) % 12;
  }

  function submitInput() {
    var err = $("fr-input-error");
    err.hidden = true;
    var dateVal = $("fr-date").value;
    if (!dateVal) {
      err.textContent = t("err.needDate");
      err.hidden = false;
      return;
    }
    var parts = dateVal.split("-");
    var birth = {
      year: parseInt(parts[0], 10),
      month: parseInt(parts[1], 10),
      day: parseInt(parts[2], 10),
      // The hour select stores a branch index; send a representative clock hour for that branch.
      hour: branchToHour(parseInt($("fr-hour").value, 10)),
      gender: $("fr-gender").value,
    };
    state.birth = birth;
    renderConfirm();
    show("confirm");
  }

  function branchToHour(branch) {
    if (branch === 0) return 0;
    return branch * 2 - 1;
  }

  // --- Step 2: confirm/edit ---------------------------------------------

  function initConfirm() {
    var daySel = $("fr-edit-day");
    for (var d = 1; d <= 31; d++) daySel.add(new Option(String(d), String(d)));
    var monthSel = $("fr-edit-month");
    populateMonths(monthSel);
    populateHours($("fr-edit-hour"));

    $("fr-confirm-edit").addEventListener("click", function () {
      var fields = $("fr-edit-fields");
      var showing = !fields.hidden;
      if (showing) {
        applyEdits();
        fields.hidden = true;
        renderConfirm();
      } else {
        loadEditFields();
        fields.hidden = false;
        $("fr-confirm-voice").hidden = !SR;
      }
    });

    $("fr-confirm-voice").addEventListener("click", function () {
      startVoice($("fr-confirm-voice"), $("fr-confirm-error"), function (text) {
        var parsed = parseSpeech(text);
        var b = state.birth;
        if (parsed.day) b.day = parsed.day;
        if (parsed.month) b.month = parsed.month;
        if (parsed.year) b.year = parsed.year;
        if (parsed.hour != null) b.hour = parsed.hour;
        if (parsed.gender) b.gender = parsed.gender;
        loadEditFields();
      });
    });

    $("fr-confirm-ok").addEventListener("click", function () {
      if (!$("fr-edit-fields").hidden) applyEdits();
      castChart();
    });
  }

  function loadEditFields() {
    var b = state.birth;
    $("fr-edit-day").value = String(b.day);
    $("fr-edit-month").value = String(b.month);
    $("fr-edit-year").value = String(b.year);
    $("fr-edit-hour").value = String(hourToBranch(b.hour));
    $("fr-edit-gender").value = b.gender;
  }

  function applyEdits() {
    var b = state.birth;
    b.day = parseInt($("fr-edit-day").value, 10);
    b.month = parseInt($("fr-edit-month").value, 10);
    b.year = parseInt($("fr-edit-year").value, 10) || b.year;
    b.hour = branchToHour(parseInt($("fr-edit-hour").value, 10));
    b.gender = $("fr-edit-gender").value;
  }

  function renderConfirm() {
    var b = state.birth;
    var line =
      t("confirm.linePrefix") + "<b>" + b.day + "/" + b.month + "/" + b.year + "</b>" +
      t("confirm.lineSolar") + "<b>" + hoursTable()[hourToBranch(b.hour)] + "</b>" +
      t("confirm.lineGender") + "<b>" + genderLabel(b.gender) + "</b>.";
    $("fr-confirm-line").innerHTML = line;
  }

  // --- Step 3: cast & render chart --------------------------------------

  function castChart() {
    var err = $("fr-confirm-error");
    var okBtn = $("fr-confirm-ok");
    err.hidden = true;
    var body = Object.assign({ lang: lang }, state.birth);
    setButtonLoading(okBtn, true);

    function done() {
      setButtonLoading(okBtn, false);
    }

    function fail(message) {
      err.textContent = message;
      err.hidden = false;
      done();
    }

    // Casting is pure, idempotent maths server-side and normally answers in well under a second, so
    // any failure is transient: a mobile-network stall, or a brief server restart/blip. Ride it out
    // rather than dead-ending the user with a connection error. Each try uses a short timeout (so a
    // stalled request is abandoned and retried quickly instead of hanging for the full 20s default),
    // and tries are spaced by exponential backoff so a few seconds of server unavailability is
    // survived. Only a real client error (4xx, e.g. bad birth data) stops early — it cannot fix
    // itself. The button keeps showing "casting…" throughout, so a retry is invisible to the user.
    var MAX_ATTEMPTS = 5;

    function retry(n, lastMessage) {
      if (n >= MAX_ATTEMPTS) {
        fail(lastMessage);
        return;
      }
      setTimeout(function () { attempt(n + 1); }, Math.min(600 * Math.pow(2, n - 1), 4000));
    }

    function attempt(n) {
      postJSON("/api/chart", body, { timeoutMs: 8000 }).then(function (res) {
        if (res.ok) {
          state.chart = res.data.chart;
          state.loadedSavedId = null;
          state.loadedSavedName = null;
          state.chatHistory = [];
          clearCompareResult();
          done();
          try {
            renderChart();
            show("chart");
          } catch (e) {
            // A rendering bug must never masquerade as a connection error or trigger pointless
            // network retries: the request succeeded, so surface a distinct failure instead.
            fail(t("err.castFail"));
          }
          return;
        }
        if (res.status < 500) {
          fail((res.data && res.data.message) || t("err.castFail"));
          return;
        }
        retry(n, (res.data && res.data.message) || t("err.castFail"));
      }).catch(function () {
        retry(n, t("err.conn"));
      });
    }

    attempt(1);
  }

  function renderChart() {
    var c = state.chart;
    renderSummary(c);
    renderBoard(c);
    renderExport();
    // Reset readings each time a new chart is cast (or the language changes).
    $("fr-aspects").innerHTML = "";
    $("fr-daivan").innerHTML = "";
    $("fr-chat-log").innerHTML = "";
    state.chatHistory = [];
    state.aspectDetails = {};
    resetProgress();
    $("fr-load-aspects").disabled = false;
    $("fr-load-daivan").disabled = false;
    // Nothing to refresh until this chart has been read at least once.
    hideRefresh("fr-refresh-aspects");
    hideRefresh("fr-refresh-daivan");
    toggleAiControls();
    updateSaveUI();
    refreshPickers();
    // A new chart means a new report. Under OLD_REPORT this is a no-op, so the old page is
    // unchanged; under NEW_FRAMEWORK_V1 it fetches the server-composed document for this chart.
    applyReportAuthority();
    // The board above renders with the engine's Vietnamese proper nouns. On the English UI, fetch a
    // professional English translation of every chart string (star names, palaces, branches, the
    // highlights) and re-render just the board/summary/export in place — the readings are untouched.
    fetchTranslations(function () {
      if (!state.chart) return;
      renderSummary(state.chart);
      renderBoard(state.chart);
      renderExport();
      refreshPickers();
    });
  }

  function renderSummary(c) {
    var h = c.highlights;
    var lunar = c.lunar;
    var b = state.birth || {};
    var wrap = $("fr-summary");
    var elCounts = c.elementBalance.counts;
    var strong = c.elementBalance.strongest;
    // The count on its own is an inventory — "Thổ 2" means nothing until the reader knows Thổ is
    // Tài on this chart. The thập thần column is that relation, fixed by the day stem with no
    // parameter to argue over, and it is the column the reading layers are required to read from.
    var gods = c.elementBalance.tenGods || {};
    var els = Object.keys(elCounts).map(function (k) {
      var god = gods[k];
      return '<span class="fr-el" data-strong="' + (k === strong ? 1 : 0) + '">' +
        tx(k) + " " + elCounts[k] +
        (god ? '<i class="fr-el-god">' + tx(god) + "</i>" : "") + "</span>";
    }).join("");

    var pillarLabels = { "Năm": t("edit.year"), "Tháng": t("edit.month"), "Ngày": t("edit.day"), "Giờ": t("edit.hour") };

    var dm = c.elementBalance.dayMaster || {};
    // Composed from the structured fields rather than from the engine's Vietnamese sentence, so the
    // English card stays consistent with its own chips: every token here goes through the same
    // deterministic glossary the branches and stems use (the model, handed the whole sentence, once
    // rendered Mão as "Rabbit" while the chips beside it said "Cat").
    var dayMasterLine = "";
    if (dm.can) {
      var roots = (dm.roots || []).map(function (r) {
        return tx(r.branch) + " " + (pillarLabels[r.pillar] || r.pillar) + " (" + tx(r.stage) + ")";
      });
      var rootWord = !roots.length
        ? t("sum.rootNone")
        : (dm.stronglyRooted ? t("sum.rootFirm") : t("sum.rootSome"));
      dayMasterLine = '<span class="fr-el-note">' +
        t("sum.nhatChu") + ": <b>" + tx(dm.can) + "</b> (" + tx(dm.element || "") + "). " +
        t("sum.nguyetLenh") + " " + tx(dm.monthBranch || "") + ": " + tx(dm.monthStage || "") +
        " — " + (dm.monthSupports ? t("sum.monthLifts") : t("sum.monthNoLift")) + ". " +
        t("sum.thongCan") + ": " + (roots.length ? roots.join(", ") + " — " : "") + rootWord +
        ".</span>";
    }

    var banMenh = c.banMenh
      ? '<span>' + t("sum.banMenh") + ": <b>" + tx(c.banMenh.name) + " (" + tx(c.banMenh.element) + ")</b></span>"
      : "";

    var tuTru = (c.pillars || []).map(function (p) {
      return '<span class="fr-el">' + (pillarLabels[p.label] || p.label) + " " + tx(p.name) + "</span>";
    }).join("");

    wrap.innerHTML =
      card(t("sum.solar"),
        "<b>" + b.day + "/" + b.month + "/" + b.year + "</b>") +
      card(t("sum.lunar"),
        lunar.day + "/" + lunar.month + "/" + lunar.year +
        (lunar.leap ? t("sum.leap") : "") + t("sum.yearWord") + "<b>" + tx(lunar.yearName) + "</b>") +
      card(t("sum.cuc"),
        "<b>" + tx(c.cucName) + "</b>" + t("sum.cucBody1") + "<b>" + tx(c.menh.branchName) +
        "</b>" + t("sum.cucBody2") + "<b>" + tx(c.than.branchName) + "</b>.") +
      (tuTru
        ? card(t("sum.tuTru"),
            '<div class="fr-elements">' + tuTru + "</div>" + banMenh)
        : "") +
      card(t("sum.nguhanh"),
        '<span>' + tx(h.elementNote || "") + '</span><div class="fr-elements">' + els + "</div>" +
        dayMasterLine +
        '<span class="fr-el-note">' + t("sum.nguhanhNote") + "</span>" +
        '<span class="fr-el-note">' + t("sum.tuTruNote") + "</span>") +
      strengthCard(c) +
      card(t("sum.personality"), tx(h.personality || "")) +
      card(t("sum.chuSao"),
        "<span>" + t("sum.canLuong") + ": <b>" + (c.canLuong ? tx(c.canLuong.text) : "") + "</b></span>" +
        "<span>" + t("sum.menhChu") + ": <b>" + tx(c.menhChu || "") + "</b> · " +
        t("sum.thanChu") + ": <b>" + tx(c.thanChu || "") + "</b></span>" +
        "<span>" + t("sum.laiNhan") + ": <b>" + tx(c.laiNhanCung || "") + "</b></span>" +
        (c.viewYear
          ? "<span>" + t("sum.namXem") + ": <b>" + tx(c.viewYear.yearName) + " (" +
            c.viewYear.year + ")</b> · " + c.viewYear.age + t("sum.tuoi") + "</span>"
          : ""));

    // A versioned, disclosed basis for the chart — which ruleset (Tứ Hóa table, day boundary, time
    // basis, timezone assumption) produced these placements, so the reading is reproducible and its
    // limits are explicit rather than hidden.
    if (c.ruleset) {
      var rs = c.ruleset;
      var note = (rs.notes && (rs.notes[lang] || rs.notes.vi)) || "";
      var method = '<span>' + note + "</span>";
      if (rs.disclaimer) method += '<span class="fr-el-note">' + tx(rs.disclaimer) + "</span>";
      wrap.innerHTML += card(t("sum.method") + " · " + (rs.id || ""), method);
    }

    // "Cơ sở luận giải & phạm vi dữ liệu" — which years this chart can actually support an annual
    // conclusion for. Exactly one year is cast as a lưu niên (the viewing year); every other year of
    // every đại vận is the year pillar plus that decade's board. The readings write a line for all of
    // them in one voice, so without this card a reader cannot tell the cast year from the rest.
    // Rendered from chart.annualProvenance, never written, so it cannot promise coverage the engine
    // does not have.
    var prov = c.annualProvenance;
    if (prov && prov.counts) {
      var order = ["FULL_ANNUAL_TUVI", "PARTIAL_ANNUAL", "DECADE_CONTEXT", "BAZI_YEAR"];
      var rows = "";
      for (var pi = 0; pi < order.length; pi++) {
        var key = order[pi];
        var n = prov.counts[key] || 0;
        if (!n) continue;
        var lab = (prov.ruleset && prov.ruleset.labels && prov.ruleset.labels[key]) || {};
        var years = (prov.years && prov.years[key]) || [];
        // The full years are few and worth naming; the partial ones are eighty and are a range.
        var shown = years.length <= 8
          ? years.join(", ")
          : years[0] + "–" + years[years.length - 1];
        rows +=
          '<span class="fr-variance-row"><b>' + (lab[lang] || lab.vi || key) + "</b> (" + n +
          " " + t("sum.provYears") + "): " + shown +
          ' <span class="fr-el-note">— ' + (lab["note_" + lang] || lab.note_vi || "") +
          "</span></span>";
      }
      if (rows) {
        rows += '<span class="fr-el-note">' + t("sum.provRule") + "</span>";
        wrap.innerHTML += card(
          t("sum.prov") + (prov.span && prov.span.length ? " · " + prov.span[0] + "–" + prov.span[1] : ""),
          rows
        );
      }
    }

    // The one placement in this chart that is a *school choice* rather than a fact, spelled out with
    // what the other table would say. Hiding it is what makes a reading unarguable: a reader whose
    // teacher uses the other Nhâm Khoa cannot tell whether the app is wrong or merely different.
    var variance = varianceItems(c);
    if (variance.length) {
      var rows = variance.map(function (v) {
        var line =
          "<b>" + tx(v.label || "") + " (" + t("sum.canWord") + " " + tx(v.can || "") + ")</b>: " +
          tx(v.tableName || "") + t("sum.varianceHere") + "<b>" + tx(v.star || "") + "</b> (" +
          tx(v.palace || "") + " · " + tx(v.branchName || "") + ")" +
          t("sum.varianceAlt") + tx(v.altTableName || "") + t("sum.varianceAlt2") + "<b>" +
          tx(v.altStar || "") + "</b> (" + tx(v.altPalace || "") + " · " + tx(v.altBranchName || "") + ").";
        if (v.samePalace) line += t("sum.varianceSame");
        else if (v.resolvesKy) line += t("sum.varianceKhoa");
        else if (v.altResolvesKy) line += t("sum.varianceKhoaAlt");
        if (v.scope) line = "<i>" + v.scope + "</i> — " + line;
        return '<span class="fr-variance-row">' + line + "</span>";
      }).join("");
      var why =
        '<span class="fr-el-note">' + t("sum.varianceWhy") +
        tx((c.ruleset && c.ruleset.tuHoaTableName) || "") + t("sum.varianceWhy2") + "</span>";
      wrap.innerHTML += card(t("sum.variance"), rows + why);
    }

    // The same disclosure mechanism, applied to độ sáng. The engine casts under two *pinned* rulesets
    // — Trung Châu (Vương Đình Chi) for tứ hóa, Thái Thứ Lang for độ sáng — and a grade decides a
    // reading ("Đắc under Tuần" and "Miếu under Tuần" are different charts), so the cells where the
    // two tables disagree are named exactly as the Nhâm Khoa choice already is. The grade shown first
    // is the one used; the alternative is comparison only, never a source. A previous build blended
    // three cells from the other column instead of disclosing them, which is what this card exists
    // to make impossible to do quietly.
    var bright = c.brightnessVariance || [];
    if (bright.length) {
      var brows = bright.map(function (v) {
        return '<span class="fr-variance-row"><b>' + tx(v.star || "") + "</b>" + t("sum.brightAt") +
          tx(v.palace || "") + " · " + tx(v.branchName || "") + t("sum.brightIs") + "<b>" +
          tx(v.grade || "") + "</b>" + t("sum.brightAlt") + tx(v.tableName || "") +
          t("sum.brightBut") + "<b>" + tx(v.altGrade || "") + "</b>" + t("sum.brightAlt") +
          tx(v.altTableName || "") + ".</span>";
      }).join("");
      wrap.innerHTML += card(
        t("sum.bright"),
        brows + '<span class="fr-el-note">' + t("sum.brightWhy") + "</span>"
      );
    }
  }

  // Every school-dependent hóa worth showing: the natal set, plus any major period a reader will
  // actually reach. Deduplicated by content, because Ngũ Hổ Độn repeats a stem across periods and the
  // same sentence four times teaches nothing, and capped at the same age the readings stop at — a
  // disclosure about the decade from 114 is noise, not transparency.
  var VARIANCE_AGE_LIMIT = 80;

  function varianceItems(c) {
    var out = [];
    var seen = {};
    (c.tuHoaVariance || []).forEach(function (v) {
      seen[v.label + v.star + v.altStar + v.palace] = true;
      out.push(v);
    });
    (c.daiVan || []).forEach(function (p) {
      if (Number(p.startAge) > VARIANCE_AGE_LIMIT) return;
      (p.tuHoaVariance || []).forEach(function (v) {
        var key = v.label + v.star + v.altStar + v.palace;
        if (seen[key]) return;
        seen[key] = true;
        var copy = {};
        for (var k in v) if (Object.prototype.hasOwnProperty.call(v, k)) copy[k] = v[k];
        copy.scope = t("sum.varianceVan") + " " + p.index + " (" + p.startAge + "-" + p.endAge + ")";
        out.push(copy);
      });
    });
    return out;
  }

  function card(title, body) {
    return '<div class="fr-sum-card"><h3>' + title + "</h3><p>" + body + "</p></div>";
  }

  // --- The strength card ---------------------------------------------------------------------
  //
  // The counts card above is an inventory and says so. This card is the other quantity, and it
  // exists because the two were being printed in one another's vocabulary: the app told the reader
  // "cột đếm là bảng kiểm kê" and then, further down the same report, asserted "Tỷ Kiếp vượng … Tài
  // nhược" — words the engine had reached by comparing two of those very counts.
  //
  // Computing the real rule was only half the repair. A derivation the reader never sees is, from
  // their side, the same as no derivation: they are handed a verdict and no way to check it. So this
  // card prints the verdict, the three gates behind it, which of them the chart passed, the exact
  // evidence for each, and the id of the ruleset that graded them — with the occurrence count shown
  // beside the verdict precisely so the reader can see it is not the basis for it.
  function strengthGates(v) {
    return (v.gates || []).map(function (g) {
      return '<span class="fr-gate" data-pass="' + (g.passed ? 1 : 0) + '">' +
        escapeHtml(lang === "en" ? (g.labelEn || g.id) : (g.label || g.id)) + " " +
        (g.passed ? "✓" : "✕") + "</span>";
    }).join("");
  }

  function strengthEvidence(v, g) {
    // Composed from tokens, never from the engine's Vietnamese sentence — the same rule the day
    // master line follows, and for the same reason: the glossary translates a star or a branch
    // reliably and a whole sentence unreliably.
    if (g.kind === "SEASON") {
      return tx(v.monthBranch || "") + " (" + tx(v.monthElement || "") + ") → " +
        tx(v.element || "") + " " +
        escapeHtml(lang === "en" ? (v.seasonalStateEn || "") : (v.seasonalStateVi || ""));
    }
    if (!(g.items || []).length) return g.passed ? "" : "—";
    if (g.kind === "ROOT") {
      return g.items.map(function (r) {
        return tx(r.branch) + " (" + tx(r.pillar) + ") · " +
          (r.stems || []).map(tx).join("/");
      }).join(", ");
    }
    return g.items.map(function (s) {
      return tx(s.can) + " (" + tx(s.pillar) + ")" + (s.relation ? " · " + tx(s.relation) : "");
    }).join(", ");
  }

  function strengthRow(name, v) {
    if (!v || !v.strengthRuleId) return "";
    var word = lang === "en" ? (v.verdictEn || v.verdict) : (v.verdictVi || v.verdict);
    var evidence = (v.gates || []).map(function (g) {
      return escapeHtml(lang === "en" ? (g.labelEn || g.id) : (g.label || g.id)) + " — " +
        (g.passed ? t("sum.gatePass") : t("sum.gateFail")) +
        (strengthEvidence(v, g) ? ": " + strengthEvidence(v, g) : "");
    }).join(" · ");
    return '<span class="fr-strength">' +
      "<b>" + escapeHtml(name) + "</b> " + tx(v.element || "") +
      ' <i class="fr-strength-word" data-rank="' + (v.rank == null ? 0 : v.rank) + '">' +
        escapeHtml(word) + "</i> " +
      '<span class="fr-strength-gates">' + strengthGates(v) + "</span>" +
      '<span class="fr-strength-why">' + evidence +
        " · " + t("sum.strengthCount") + ": " + (v.occurrenceCount == null ? 0 : v.occurrenceCount) +
      "</span>" +
    "</span>";
  }

  function strengthCard(c) {
    var b = c.elementBalance || {};
    var dm = b.dayMasterStrength || {};
    var gods = b.tenGodStrength || {};
    var rules = b.strengthRuleset || {};
    if (!dm.strengthRuleId && !Object.keys(gods).length) return "";
    var rows = "";
    if (dm.strengthRuleId) rows += strengthRow(t("sum.nhatChu") + " " + tx(dm.can || ""), dm);
    TEN_GOD_ORDER.forEach(function (g) {
      if (gods[g]) rows += strengthRow(tx(g), gods[g]);
    });
    return card(t("sum.strength"),
      '<span class="fr-el-note">' + t("sum.strengthNote") + "</span>" +
      '<div class="fr-strengths">' + rows + "</div>" +
      '<span class="fr-el-note">' + t("sum.strengthRule") + ": " +
        escapeHtml(rules.version || "") + (rules.status ? " (" + escapeHtml(rules.status) + ")" : "") +
      "</span>");
  }

  // The five thập thần groups in the engine's canonical order, so the card lists them the same way
  // the brief does rather than in whatever order the JSON happened to serialise.
  var TEN_GOD_ORDER = ["Tỷ Kiếp", "Thực Thương", "Tài", "Quan Sát", "Ấn"];

  function renderBoard(c) {
    var board = $("fr-chart");
    board.innerHTML = "";
    c.palaces.forEach(function (p) {
      var cell = document.createElement("div");
      cell.className = "fr-cell";
      var pos = GRID[p.branch];
      cell.style.gridColumn = String(pos[0]);
      cell.style.gridRow = String(pos[1]);
      if (p.branch === c.menh.branch) cell.setAttribute("data-menh", "1");

      var stars = p.stars.map(function (s) {
        var b = s.bright
          ? ' <b class="fr-star-bright" title="' + tx(s.bright) + '">' + s.bright.charAt(0) + "</b>"
          : "";
        return '<span class="fr-star" data-kind="' + s.kind + '">' + tx(s.name) + b + "</span>";
      }).join("");

      var dh = "";
      if (p.daiHan) {
        dh = '<span class="fr-cell-daihan" title="' + t("cell.daiHan") + " " + p.daiHan.index +
          '">' + t("cell.daiHan") + " " + p.daiHan.index + " · " + p.daiHan.startAge + "–" +
          p.daiHan.endAge + "</span>";
      }

      cell.innerHTML =
        '<div class="fr-cell-head"><span class="fr-cell-name">' + tx(p.name) +
        '</span><span class="fr-cell-branch">' + tx(p.branchName) + " · " + tx(p.can) + "</span></div>" +
        (p.isThan ? '<span class="fr-cell-than">' + t("cell.than") + '</span>' : "") + dh +
        '<div class="fr-stars">' + (stars || '<span class="fr-star" data-kind="phụ">—</span>') + "</div>";
      board.appendChild(cell);
    });

    var center = document.createElement("div");
    center.className = "fr-center";
    center.innerHTML =
      "<h3>" + (state.birth.gender === "nam" ? t("center.male") : t("center.female")) + "</h3>" +
      "<p>" + c.lunar.day + "/" + c.lunar.month + "/" + c.lunar.year +
      t("center.al") + tx(c.lunar.yearName) + "</p>" +
      "<p>" + tx(c.cucName) + t("center.menh") + tx(c.menh.branchName) + "</p>" +
      "<p>" + t("center.hour") + tx(c.hourName) + "</p>" +
      (c.viewYear ? "<p>" + t("sum.namXem") + ": " + tx(c.viewYear.yearName) + " (" +
        c.viewYear.year + ") · " + c.viewYear.age + t("sum.tuoi") + "</p>" : "") +
      '<p class="fr-legend">' + t("legend.bright") + "</p>" +
      '<p class="fr-legend">' + t("legend.luu") + "</p>";
    board.appendChild(center);
  }

  // --- Step 3: export the normalised birth metadata ---------------------

  // The single source of truth for the confirmed, normalised birth data. Everything the user
  // sees or exports is derived from here — never from the raw voice transcript — so the export
  // and the on-screen chart always agree and only accurate date/hour/gender values are used.
  function birthMetadata() {
    var b = state.birth || {};
    var c = state.chart;
    var branch = hourToBranch(b.hour);
    return {
      gender: b.gender,
      genderLabel: genderLabel(b.gender),
      day: b.day,
      month: b.month,
      year: b.year,
      hourBranch: branch,
      hourLabel: hoursTable()[branch],
      lunar: c ? c.lunar : null,
      cucName: c ? c.cucName : null,
      menh: c ? c.menh.branchName : null,
      than: c ? c.than.branchName : null,
    };
  }

  function exportText() {
    var md = birthMetadata();
    var c = state.chart;
    var lines = [
      t("export.heading"),
      "",
      t("export.gender") + ": " + md.genderLabel,
      t("export.date") + ": " + md.day + "/" + md.month + "/" + md.year,
      t("export.hour") + ": " + md.hourLabel,
    ];
    if (md.lunar) {
      lines.push(t("export.lunar") + ": " + md.lunar.day + "/" + md.lunar.month + "/" +
        md.lunar.year + (md.lunar.leap ? t("sum.leap") : "") + t("sum.yearWord") + tx(md.lunar.yearName));
    }
    if (md.cucName) {
      lines.push(t("export.cuc") + ": " + tx(md.cucName) +
        t("sum.cucBody1") + tx(md.menh) + t("sum.cucBody2") + tx(md.than) + ".");
    }
    if (c && c.ruleset) {
      var rnote = (c.ruleset.notes && (c.ruleset.notes[lang] || c.ruleset.notes.vi)) || "";
      lines.push(t("sum.method") + " (" + (c.ruleset.id || "") + "): " + rnote);
    }
    // The school choice travels with the chart. An exported/shared chart that omits it invites
    // exactly the "your Hóa Khoa is in the wrong palace" argument this disclosure exists to settle.
    // The co-location clause travels with it too, from the same strings the card uses: the export
    // and the card must not be able to say different things about one placement.
    if (c) {
      varianceItems(c).forEach(function (v) {
        var line =
          t("sum.variance") + ": " + tx(v.label || "") + " (" + t("sum.canWord") + " " +
          tx(v.can || "") + ") — " + tx(v.tableName || "") + t("sum.varianceHere") + tx(v.star || "") +
          " (" + tx(v.palace || "") + " · " + tx(v.branchName || "") + ")" + t("sum.varianceAlt") +
          tx(v.altTableName || "") + t("sum.varianceAlt2") + tx(v.altStar || "") + " (" +
          tx(v.altPalace || "") + " · " + tx(v.altBranchName || "") + ").";
        if (v.samePalace) line += t("sum.varianceSame");
        else if (v.resolvesKy) line += t("sum.varianceKhoa");
        else if (v.altResolvesKy) line += t("sum.varianceKhoaAlt");
        lines.push(line);
      });
    }
    return lines.join("\n");
  }

  function renderExport() {
    var box = $("fr-export-box");
    if (box) box.textContent = exportText();
    var status = $("fr-export-status");
    if (status) { status.hidden = true; status.classList.remove("fr-export-err"); }
  }

  function setExportStatus(msg, isErr) {
    var el = $("fr-export-status");
    if (!el) return;
    el.textContent = msg;
    el.hidden = false;
    el.classList.toggle("fr-export-err", !!isErr);
  }

  function fallbackCopy(text, done) {
    try {
      var ta = document.createElement("textarea");
      ta.value = text;
      ta.setAttribute("readonly", "");
      ta.style.position = "absolute";
      ta.style.left = "-9999px";
      document.body.appendChild(ta);
      ta.select();
      var ok = document.execCommand("copy");
      document.body.removeChild(ta);
      done(ok);
    } catch (e) {
      done(false);
    }
  }

  function copyExport() {
    var text = $("fr-export-box").textContent;
    var done = function (ok) { setExportStatus(ok ? t("export.copied") : t("export.copyFail"), !ok); };
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(function () { done(true); }, function () { fallbackCopy(text, done); });
    } else {
      fallbackCopy(text, done);
    }
  }

  function downloadExport() {
    var md = birthMetadata();
    var text = $("fr-export-box").textContent;
    var name = "fate-reader-" + md.year + "-" + pad(md.month) + "-" + pad(md.day) + ".txt";
    try {
      var blob = new Blob([text], { type: "text/plain;charset=utf-8" });
      var url = URL.createObjectURL(blob);
      var a = document.createElement("a");
      a.href = url;
      a.download = name;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      setTimeout(function () { URL.revokeObjectURL(url); }, 1000);
      setExportStatus(t("export.saved"), false);
    } catch (e) {
      setExportStatus(t("export.copyFail"), true);
    }
  }

  function initExport() {
    var copyBtn = $("fr-export-copy");
    var dlBtn = $("fr-export-download");
    if (copyBtn) copyBtn.addEventListener("click", copyExport);
    if (dlBtn) dlBtn.addEventListener("click", downloadExport);
  }

  // --- Step 3: share selected sections by email -------------------------
  //
  // The reader ticks which parts of the result they want to send — each summary card, the readings,
  // and the chart itself (rendered to a PNG and attached) — types a recipient, and the server relays
  // it through Azure Communication Services email. The whole panel hides itself when email is
  // unconfigured (config.email false), like every other optional capability.

  // Small interpolating translate: t() then replace {name} tokens from `params`.
  function tp(key, params) {
    var s = t(key);
    if (params) Object.keys(params).forEach(function (k) {
      s = s.replace("{" + k + "}", params[k]);
    });
    return s;
  }

  // The ordered list of shareable sections currently on screen. Each descriptor carries a stable id
  // (so a rebuild can keep the reader's ticks), a human title, and a function that returns the
  // section's plain text at send time — read live from the DOM so late-loading readings are included.
  function collectShareSections() {
    var out = [];
    var summary = $("fr-summary");
    if (summary) {
      var cards = summary.querySelectorAll(".fr-sum-card");
      for (var i = 0; i < cards.length; i++) {
        (function (card, idx) {
          var h3 = card.querySelector("h3");
          var title = h3 ? h3.textContent.trim() : t("panel.export.title");
          out.push({
            id: "sum:" + idx,
            title: title,
            getText: function () { return cardBodyText(card); },
          });
        })(cards[i], i);
      }
    }
    // The chart, sent as an image attachment.
    if (state.chart) {
      out.push({ id: "chart", title: t("share.sec.chart"), isChart: true, getText: function () { return ""; } });
    }
    // The composed report, when the server is serving NEW_FRAMEWORK_V1. The rows sent for it are a
    // courtesy only: the export route recomposes the document server-side under NEW and discards
    // whatever the page posted, because a PDF built from browser-assembled rows is the browser
    // choosing the pipeline. Offering it here is what stops the picker being empty on NEW, where the
    // old panels are hidden.
    var report = $("fr-report");
    if (state.reportFramework === "NEW_FRAMEWORK_V1" && report && report.querySelector(".fr-report-line")) {
      out.push({
        id: "report",
        title: t("panel.report.title"),
        getText: function () { return reportText(report); },
      });
    }
    // The six-aspect readings, if they've been loaded.
    var aspects = $("fr-aspects");
    if (aspects && aspects.querySelector(".fr-aspect")) {
      out.push({
        id: "aspects",
        title: t("panel.aspects.title"),
        getText: function () { return aspectsText(); },
      });
    }
    // The đại vận overview + periods, if loaded.
    var daivan = $("fr-daivan");
    if (daivan && (daivan.querySelector(".fr-dv-summary") || daivan.querySelector(".fr-dv-period"))) {
      out.push({
        id: "daivan",
        title: t("panel.daivan.title"),
        getText: function () { return daiVanText(); },
      });
    }
    return out;
  }

  // A summary card's body as clean text: its title <h3> dropped, inline element chips separated by
  // "  ·  " and block rows by newlines, so a run-on of styled spans reads as a tidy list.
  function cardBodyText(card) {
    var lines = [];
    var kids = card.childNodes;
    for (var i = 0; i < kids.length; i++) {
      var node = kids[i];
      if (node.nodeType === 1 && node.tagName === "H3") continue;
      collectTextRows(node, lines);
    }
    return lines.join("\n").replace(/\n{3,}/g, "\n\n").trim();
  }

  // Walk a node, emitting a text row per block-ish container and joining inline chips with " · ".
  function collectTextRows(node, lines) {
    if (node.nodeType === 3) {
      var txt = node.textContent.replace(/\s+/g, " ").trim();
      if (txt) lines.push(txt);
      return;
    }
    if (node.nodeType !== 1) return;
    if (node.classList && node.classList.contains("fr-elements")) {
      var chips = node.querySelectorAll(".fr-el");
      var parts = [];
      for (var j = 0; j < chips.length; j++) {
        var c = chips[j].textContent.replace(/\s+/g, " ").trim();
        if (c) parts.push(c);
      }
      if (parts.length) lines.push(parts.join("  ·  "));
      return;
    }
    if (node.tagName === "SPAN" || node.tagName === "DIV") {
      var t2 = node.textContent.replace(/\s+/g, " ").trim();
      if (t2) lines.push(t2);
      return;
    }
    var fallback = node.textContent.replace(/\s+/g, " ").trim();
    if (fallback) lines.push(fallback);
  }

  // The markers a collected row can carry into the email/PDF renderers. "▸"/"▹" are the two heading
  // levels; the "◆ ◈ ◇ ◊" family marks the two closing panels a reading ends with — the "Nói gọn"
  // takeaways and the "Nói bằng hình ảnh" retelling. On screen those sit in a tinted box of their
  // own precisely so a reader can see they restate what came above; flattened into the same bullets
  // as the technical argument they lose that, and an emailed or exported reading reads as if the
  // conclusion were simply more analysis. The markers are what let both renderers rebuild the box.
  var MARK_PANEL = "\u25C6";      // ◆ opens a summary panel; the rest of the row is its label
  var MARK_PANEL_HEAD = "\u25C8"; // ◈ a heading inside the panel
  var MARK_PANEL_LINE = "\u25C7"; // ◇ a prose row inside the panel
  var MARK_PANEL_ITEM = "\u25CA"; // ◊ a dashed takeaway inside the panel
  var PANEL_MARKS = MARK_PANEL + MARK_PANEL_HEAD + MARK_PANEL_LINE + MARK_PANEL_ITEM;

  // Which marker a rendered row maps to, keyed by the class the renderer gave it.
  var ROW_MARKS = {
    "fr-plain-title": MARK_PANEL,
    "fr-plain-item": MARK_PANEL_ITEM,
    "fr-dv-story-title": MARK_PANEL,
    "fr-dv-story-head": MARK_PANEL_HEAD,
    "fr-dv-story-line": MARK_PANEL_LINE,
  };

  function markRow(className, text) {
    var mark = ROW_MARKS[className];
    return mark ? mark + " " + text : text;
  }

  // Copy a rendered reading back out as text, one rendered row per line. The rows are block
  // elements, so textContent alone glues them into a run-on ("…ổn định.Nói gọn:– Bạn hợp…") and
  // leaves the email/PDF collectors guessing where the seams were — which is exactly the defect
  // their glued-sentence heuristics exist to repair. Reading the rows directly removes the guess,
  // and lets each row keep the panel marker its class implies.
  function readingText(el) {
    if (!el) return "";
    var rows = el.querySelectorAll(
      ".fr-daivan-item, .fr-plain-title, .fr-plain-item, .fr-dv-story-title, .fr-dv-story-head, .fr-dv-story-line"
    );
    if (!rows.length) return el.textContent.replace(/\n{2,}/g, "\n").trim();
    var out = [];
    for (var i = 0; i < rows.length; i++) {
      var line = rows[i].textContent.replace(/\s+/g, " ").trim();
      if (line) out.push(markRow(rows[i].className, line));
    }
    return out.join("\n");
  }

  function aspectsText() {
    var out = [];
    var cards = $("fr-aspects").querySelectorAll(".fr-aspect");
    for (var i = 0; i < cards.length; i++) {
      var card = cards[i];
      var h4 = card.querySelector("h4");
      var sum = card.querySelector(".fr-aspect-summary");
      var detail = card.querySelector(".fr-aspect-detail");
      var block = [];
      if (h4) block.push("▸ " + h4.textContent.trim());
      if (sum) block.push(sum.textContent.trim());
      if (detail && !detail.hidden && detail.textContent.trim()) {
        block.push(readingText(detail));
      }
      out.push(block.join("\n"));
    }
    return out.join("\n\n");
  }

  function daiVanText() {
    var out = [];
    var root = $("fr-daivan");
    var sum = root.querySelector(".fr-dv-summary");
    // The overview is now paragraphs plus a picture panel of block rows, so textContent alone would
    // glue "…giao sang vận sau.Nói bằng hình ảnh:Bạn là một cái cây." into one run-on sentence for
    // the email and PDF exports. Read the rows instead, exactly as readingText does.
    if (sum) {
      var rows = sum.querySelectorAll("h4, p, .fr-dv-story-title, .fr-dv-story-head, .fr-dv-story-line");
      if (rows.length) {
        var lines = [];
        for (var r = 0; r < rows.length; r++) {
          var row = rows[r].textContent.replace(/\s+/g, " ").trim();
          if (row) lines.push(markRow(rows[r].className, row));
        }
        out.push(lines.join("\n"));
      } else {
        out.push(sum.textContent.replace(/\n{2,}/g, "\n").trim());
      }
    }
    var periods = root.querySelectorAll(".fr-dv-period");
    for (var i = 0; i < periods.length; i++) {
      var label = periods[i].querySelector(".fr-dv-label");
      var body = periods[i].querySelector(".fr-dv-body");
      var block = [];
      if (label) block.push("▸ " + label.textContent.trim());
      if (body && !body.hidden && body.textContent.trim()) {
        block.push(readingText(body));
      }
      out.push(block.join("\n"));
    }
    return out.join("\n\n");
  }

  // Rebuild one picker's checkbox list, preserving which ids were ticked (default: everything on
  // first build). Two panels use the same picker — email and PDF export — and they hold their ticks
  // independently, so each keeps its own host element and its own previous state.
  function fillSectionPicker(host) {
    if (!host) return;
    var prev = {};
    var hadAny = false;
    var boxes = host.querySelectorAll("input[type=checkbox]");
    for (var b = 0; b < boxes.length; b++) { prev[boxes[b].value] = boxes[b].checked; hadAny = true; }

    var sections = collectShareSections();
    host.innerHTML = "";
    if (!sections.length) return;

    sections.forEach(function (sec) {
      var label = document.createElement("label");
      label.className = "fr-share-opt";
      var cb = document.createElement("input");
      cb.type = "checkbox";
      cb.value = sec.id;
      cb.checked = hadAny ? (prev[sec.id] !== false) : true;
      var span = document.createElement("span");
      span.textContent = sec.title;
      label.appendChild(cb);
      label.appendChild(span);
      host.appendChild(label);
    });
  }

  // The sections a picker currently has ticked, resolved against the live descriptors so their
  // getText() reads the DOM as it is now.
  function pickedSections(hostId) {
    var host = $(hostId);
    var checked = {};
    if (host) {
      var boxes = host.querySelectorAll("input[type=checkbox]:checked");
      for (var i = 0; i < boxes.length; i++) checked[boxes[i].value] = true;
    }
    return {
      selected: collectShareSections().filter(function (s) { return checked[s.id]; }),
      includeChart: !!checked["chart"],
    };
  }

  function refreshShareSections() {
    // Drop any "sent"/error status that belongs to a previously shown chart — a chart that has
    // never been emailed must not display another chart's send result.
    if (state.shareStatusKey !== null && state.shareStatusKey !== currentShareKey()) {
      clearShareStatus();
    }
    fillSectionPicker($("fr-share-sections"));
  }

  // Both panels offer the same sections, so they are rebuilt together — a late-loading reading has
  // to appear in the email picker and the PDF picker alike.
  function refreshPickers() {
    refreshShareSections();
    refreshPdfSections();
  }

  // Render the chart board to a PNG data URL by drawing it on a canvas from the chart data — this
  // never taints the canvas (no external images), so it works on every browser including iOS Safari,
  // unlike SVG/foreignObject rasterisation.
  function chartToPng() {
    var c = state.chart;
    if (!c || !c.palaces) return null;
    var canvas = document.createElement("canvas");
    var ctx = canvas.getContext ? canvas.getContext("2d") : null;
    if (!ctx) return null;
    var SIZE = 1600, cell = SIZE / 4;
    canvas.width = SIZE;
    canvas.height = SIZE;

    ctx.fillStyle = "#fbf7ef";
    ctx.fillRect(0, 0, SIZE, SIZE);
    ctx.textBaseline = "top";

    c.palaces.forEach(function (p) {
      var pos = GRID[p.branch];
      if (!pos) return;
      drawPalace(ctx, p, (pos[0] - 1) * cell, (pos[1] - 1) * cell, cell, p.branch === c.menh.branch);
    });
    drawChartCenter(ctx, c, cell, cell, cell * 2);

    // Outer frame.
    ctx.strokeStyle = "#b8860b";
    ctx.lineWidth = 3;
    ctx.strokeRect(1.5, 1.5, SIZE - 3, SIZE - 3);
    try { return canvas.toDataURL("image/png"); } catch (e) { return null; }
  }

  function drawPalace(ctx, p, x, y, size, isMenh) {
    var pad = 16;
    ctx.strokeStyle = "#e2d9c3";
    ctx.lineWidth = 1;
    ctx.strokeRect(x + 0.5, y + 0.5, size - 1, size - 1);
    if (isMenh) {
      ctx.strokeStyle = "#b8860b";
      ctx.lineWidth = 3;
      ctx.strokeRect(x + 3, y + 3, size - 6, size - 6);
    }
    // Clip everything to this cell so a long name can never bleed into a neighbour or off the image.
    ctx.save();
    ctx.beginPath();
    ctx.rect(x, y, size, size);
    ctx.clip();
    // Header: palace name (left, accent) and branch · can (right, muted).
    ctx.textAlign = "left";
    ctx.fillStyle = "#b8860b";
    ctx.font = "700 24px 'Segoe UI', system-ui, sans-serif";
    ctx.fillText(tx(p.name), x + pad, y + pad);
    ctx.textAlign = "right";
    ctx.fillStyle = "#8a8577";
    ctx.font = "16px 'Segoe UI', system-ui, sans-serif";
    ctx.fillText(tx(p.branchName) + " · " + tx(p.can), x + size - pad, y + pad + 4);
    ctx.textAlign = "left";

    var cursorY = y + pad + 34;
    if (p.isThan) {
      ctx.fillStyle = "#b8860b";
      ctx.font = "600 14px 'Segoe UI', system-ui, sans-serif";
      ctx.fillText("· " + t("cell.than"), x + pad, cursorY);
      cursorY += 20;
    }
    if (p.daiHan) {
      ctx.fillStyle = "#8a8577";
      ctx.font = "14px 'Segoe UI', system-ui, sans-serif";
      ctx.fillText(t("cell.daiHan") + " " + p.daiHan.index + " · " + p.daiHan.startAge + "–" + p.daiHan.endAge, x + pad, cursorY);
      cursorY += 20;
    }

    // Stars flow across the cell width; a name too wide for a whole line (common in English) wraps at
    // word boundaries onto continuation lines instead of running off the edge, and the cell clip above
    // hides any small residual overrun, so nothing overlaps a neighbouring palace.
    //
    // A crowded palace must still show ALL of its stars. This used to stop drawing the moment it ran
    // out of vertical room, and because the engine appends the annual (lưu) stars last, the first
    // things dropped were the lưu tứ hóa — the single most important overlay for reading the current
    // year. On a real chart the Tỵ palace held fifteen stars and lost its "L.Hóa Khoa (Văn Xương)",
    // so the exported chart showed three of the year's four transformations and silently hid the
    // fourth, while the reading below it discussed all four. The layout now measures itself first and
    // shrinks the type until everything fits, which is what a printed lá số does.
    var stars = (p.stars || []).map(function (s) {
      return { text: tx(s.name) + (s.bright ? " " + s.bright.charAt(0) : ""), kind: s.kind };
    });
    if (!stars.length) stars = [{ text: "—", kind: "phụ" }];
    var contentW = size - pad * 2;
    var bottom = y + size - 8;
    var scales = [1, 0.92, 0.84, 0.76, 0.68, 0.6, 0.54, 0.48];
    var scale = scales[scales.length - 1];
    for (var si = 0; si < scales.length; si++) {
      if (layoutStars(ctx, stars, x + pad, cursorY + 4, contentW, bottom, scales[si], false)) {
        scale = scales[si];
        break;
      }
    }
    layoutStars(ctx, stars, x + pad, cursorY + 4, contentW, bottom, scale, true);
    ctx.restore();
  }

  // Lay a palace's stars out, drawing them only when `draw` is set. Returns whether every star fitted
  // in the space available, which is what lets drawPalace pick the largest type size that shows the
  // whole cell rather than quietly discarding the tail of the list.
  function layoutStars(ctx, stars, left, top, contentW, bottom, scale, draw) {
    var lineH = Math.max(11, Math.round(26 * scale));
    var gap = Math.max(6, Math.round(14 * scale));
    var sx = left;
    var sy = top;
    var fitted = true;
    for (var i = 0; i < stars.length; i++) {
      var s = stars[i];
      ctx.font = starFont(s.kind, scale);
      var w = ctx.measureText(s.text).width;
      if (w <= contentW) {
        if (sx + w > left + contentW && sx > left) { sx = left; sy += lineH; }
        if (sy + lineH > bottom) { fitted = false; break; }
        if (draw) {
          ctx.fillStyle = starColor(s.kind);
          ctx.fillText(s.text, sx, sy);
        }
        sx += w + gap;
      } else {
        if (sx > left) { sx = left; sy += lineH; }
        var wrapped = wrapToken(ctx, s.text, contentW);
        for (var li = 0; li < wrapped.length; li++) {
          if (sy + lineH > bottom) { fitted = false; break; }
          if (draw) {
            ctx.fillStyle = starColor(s.kind);
            ctx.fillText(wrapped[li], left, sy);
          }
          sy += lineH;
        }
        if (!fitted) break;
        sx = left;
      }
    }
    return fitted;
  }

  // Break a single label into lines no wider than maxWidth, splitting only at spaces. A word that is
  // itself wider than the line is kept whole (the palace clip trims any tiny overrun) rather than
  // dropped, so a star name is never silently lost.
  function wrapToken(ctx, text, maxWidth) {
    var words = String(text).split(" ");
    var lines = [];
    var cur = "";
    for (var i = 0; i < words.length; i++) {
      var word = words[i];
      var trial = cur ? cur + " " + word : word;
      if (!cur || ctx.measureText(trial).width <= maxWidth) {
        cur = trial;
      } else {
        lines.push(cur);
        cur = word;
      }
    }
    if (cur) lines.push(cur);
    return lines;
  }

  // The star type sizes, scaled by drawPalace so a crowded palace shrinks to fit rather than losing
  // its last stars. The weight/size ratio between the kinds is preserved at every scale.
  function starFont(kind, scale) {
    var k = scale || 1;
    var px = 18;
    var weight = "";
    if (kind === "chính") { px = 21; weight = "700 "; }
    else if (kind === "hóa") { px = 20; weight = "600 "; }
    else if (kind === "tuần" || kind === "triệt") { px = 17; weight = "700 "; }
    return weight + Math.max(9, Math.round(px * k)) + "px 'Segoe UI', system-ui, sans-serif";
  }
  function starColor(kind) {
    if (kind === "chính") return "#1c1b22";
    if (kind === "hóa") return "#b8860b";
    if (kind === "tuần" || kind === "triệt") return "#b91c1c";
    if (kind === "lưu") return "#0e7490";
    return "#6b6658";
  }

  function drawChartCenter(ctx, c, x, y, size) {
    ctx.fillStyle = "#fff";
    ctx.fillRect(x, y, size, size);
    ctx.strokeStyle = "#e2d9c3";
    ctx.lineWidth = 1;
    ctx.strokeRect(x + 0.5, y + 0.5, size - 1, size - 1);

    var cx = x + size / 2;
    ctx.textAlign = "center";
    var lines = [
      { s: state.birth.gender === "nam" ? t("center.male") : t("center.female"), f: "700 26px 'Segoe UI', system-ui, sans-serif", col: "#b8860b" },
      { s: c.lunar.day + "/" + c.lunar.month + "/" + c.lunar.year + t("center.al") + tx(c.lunar.yearName), f: "18px 'Segoe UI', system-ui, sans-serif", col: "#1c1b22" },
      { s: tx(c.cucName) + t("center.menh") + tx(c.menh.branchName), f: "18px 'Segoe UI', system-ui, sans-serif", col: "#1c1b22" },
      { s: t("center.hour") + tx(c.hourName), f: "18px 'Segoe UI', system-ui, sans-serif", col: "#1c1b22" },
    ];
    if (c.viewYear) {
      lines.push({ s: t("sum.namXem") + ": " + tx(c.viewYear.yearName) + " (" + c.viewYear.year + ")", f: "16px 'Segoe UI', system-ui, sans-serif", col: "#8a8577" });
    }
    var ty = y + size / 2 - (lines.length * 30) / 2;
    lines.forEach(function (ln) {
      ctx.font = ln.f;
      ctx.fillStyle = ln.col;
      ctx.fillText(ln.s, cx, ty);
      ty += 32;
    });
    ctx.textAlign = "left";
  }

  function escapeHtml(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  // A paragraph longer than this reads as a wall of text in an inbox, so it is split further at
  // sentence boundaries until each row is comfortably scannable.
  var MAX_PARA_CHARS = 300;

  // Matches an inline sub-heading label: a Title-case phrase of up to five words ending in a colon,
  // e.g. "Core temperament:", "Mind and expression:", "Current developmental window:". Kept tight —
  // no sentence punctuation inside, at most five words — so an ordinary mid-sentence colon is left
  // alone. Copied readings often glue such a label straight onto the previous sentence
  // ("…writing.Inner tension: …"); this is what lets us find and promote it.
  var HEADING_LABEL = "[A-ZÀ-Ỹ][^\\s:.!?\\n]*(?:\\s+[^\\s:.!?\\n]+){0,4}:";
  var INLINE_HEADING = new RegExp("([^\\s.!?\\u2026]*)([.!?\\u2026])\\s+(" + HEADING_LABEL + ")\\s+", "g");
  var LEADING_HEADING = new RegExp("^(" + HEADING_LABEL + ")\\s+");

  // The dot after a one-letter word is an abbreviation, not a full stop. The chart names every
  // annual star with an "L." prefix ("L.Hóa Lộc", "L.Lộc Tồn" — kind "lưu"), and a reading writes
  // them into ordinary prose: "In 2026, L. Hóa Lộc on Thiên Đồng supports personal confidence…".
  // Read as a sentence end, that dot cut the bullet mid-thought and left a dangling "In 2026, L."
  // above the rest of its own sentence, so every seam test below skips a lone initial.
  var ENDS_WITH_INITIAL = /(?:^|[\s("'\u2018\u201c])[A-Za-zÀ-Ỹà-ỹ][.]$/;
  var GLUED_SENTENCE = /([^\s.!?\u2026]*)([.!?\u2026])([A-ZÀ-Ỹ])/g;

  var TERMINATORS = ".!?\u2026";

  // Cut a paragraph into sentences. Written as a scan rather than a match() regex because the two
  // must-hold properties are hard to see in a pattern and easy to lose: the pieces are contiguous
  // slices covering the whole paragraph, so **no text can ever be dropped**, and a break is only
  // taken at a terminator that both ends a real sentence (whitespace or end of text after it) and
  // is not an abbreviation's dot. The old regex satisfied neither: "In 2026, L.Hóa Lộc supports…"
  // matched nothing up to the dot, so "In 2026, L." vanished from the email entirely.
  function splitSentences(seg) {
    var out = [];
    var start = 0;
    for (var i = 0; i < seg.length; i++) {
      if (TERMINATORS.indexOf(seg.charAt(i)) < 0) continue;
      var end = i;
      while (end + 1 < seg.length && TERMINATORS.indexOf(seg.charAt(end + 1)) >= 0) end++; // "…" / "?!"
      i = end;
      // A terminator glued onto the next word is mid-sentence, not a boundary.
      if (end + 1 < seg.length && !/\s/.test(seg.charAt(end + 1))) continue;
      var piece = seg.slice(start, end + 1);
      if (ENDS_WITH_INITIAL.test(piece)) continue; // "…, L." — keep the sentence together
      out.push(piece);
      start = end + 1;
    }
    if (start < seg.length) out.push(seg.slice(start));
    return out;
  }

  // Break a long paragraph into shorter ones at sentence boundaries, grouping whole sentences so no
  // row runs much past MAX_PARA_CHARS. Short paragraphs are returned untouched.
  function splitLongParagraph(seg) {
    if (seg.length <= MAX_PARA_CHARS) return [seg];
    var sentences = splitSentences(seg);
    var out = [];
    var cur = "";
    sentences.forEach(function (s) {
      s = s.trim();
      if (!s) return;
      if (cur && (cur.length + 1 + s.length) > MAX_PARA_CHARS) {
        out.push(cur);
        cur = s;
      } else {
        cur = cur ? cur + " " + s : s;
      }
    });
    if (cur) out.push(cur);
    return out;
  }

  // Turn one run-on block into scannable rows: promote inline "Label:" headings to their own "▹"
  // detail rows — rendered one level *under* the section's own "▸" sub-heading, so e.g. the
  // "Mental style:", "Outer conduct:", "Cautionary pattern:" lead-ins inside an aspect's deep reading
  // nest beneath that aspect rather than reading level with the next aspect — and split the prose
  // between them into short paragraphs. A row that is already a "▸" heading or "▹" detail is left
  // as-is.
  function splitBlock(line) {
    if (line.charAt(0) === "\u25B8" || line.charAt(0) === "\u25B9") return [line];
    // A panel row keeps its marker, so the renderers can rebuild the tinted box the app shows. Its
    // heading and takeaway rows are already short and deliberately shaped, so only a prose row is
    // split — and every piece carries the marker forward, or the tail of a long paragraph would
    // fall out of the box it belongs to.
    var panelMark = line.charAt(0);
    if (PANEL_MARKS.indexOf(panelMark) >= 0) {
      var rest = line.slice(1).trim();
      if (!rest) return [];
      if (panelMark !== MARK_PANEL_LINE) return [panelMark + " " + rest];
      return splitLongParagraph(rest).map(function (p) { return panelMark + " " + p; });
    }
    // A sentence-ending mark glued straight onto the next capitalised word is a copied-text defect
    // ("…writing.Inner…"); restore the space so heading and sentence detection can see the seam.
    // An abbreviation's dot is left glued ("L.Hóa Lộc" is one star name, not two sentences) —
    // spacing it out would manufacture exactly the false sentence end this guards against.
    line = line.replace(GLUED_SENTENCE, function (m, word, punct, next) {
      return word.length <= 1 ? m : word + punct + " " + next;
    });
    var marked = line.replace(INLINE_HEADING, function (m, word, endPunct, label) {
      if (word.length <= 1) return m; // "…, L. Hóa Lộc bring:" — an initial, not a sentence end
      return word + endPunct + "\n\u25B9 " + label + "\n";
    });
    marked = marked.replace(LEADING_HEADING, "\u25B9 $1\n");
    var pieces = [];
    marked.split(/\n+/).forEach(function (seg) {
      seg = seg.trim();
      if (!seg) return;
      if (seg.charAt(0) === "\u25B8" || seg.charAt(0) === "\u25B9") {
        pieces.push(seg);
        return;
      }
      splitLongParagraph(seg).forEach(function (p) { pieces.push(p); });
    });
    return pieces;
  }

  // Split a section's plain text into clean rows: a section's own sub-headings are prefixed "▸" by
  // the collectors, the rest are the paragraphs/points copied from the reading. A copied reading
  // often arrives as one long run-on block, sometimes with inline "Label:" sub-headings glued onto
  // the previous sentence; splitBlock() analyses each block, promotes those inline labels to "▹"
  // detail rows nested under the "▸" heading, and breaks the prose into scannable paragraphs so no
  // email row is a wall of text.
  function sectionLines(body) {
    var out = [];
    String(body).split(/\n+/)
      .map(function (l) { return l.replace(/\s+/g, " ").trim(); })
      // A takeaway from the plain-language block arrives as "– Bạn hợp…"; the renderer below turns
      // every paragraph into a bullet already, so keeping the dash would print two markers.
      .map(function (l) { return l.replace(/^[–—-]\s+/, ""); })
      .filter(function (l) { return l.length; })
      .forEach(function (line) {
        splitBlock(line).forEach(function (piece) { out.push(piece); });
      });
    return out;
  }

  // Render a section body as tidy email HTML: a "▸" row becomes a bold section sub-heading, a "▹"
  // row becomes a smaller, indented detail sub-heading nested under it, and the paragraphs under
  // either become a bulleted list — indented, with a left rule, when they sit under a "▹" detail —
  // so a long copied reading reads as a scannable, correctly-nested outline instead of one dense
  // block of text.
  //
  // A "◆" row opens the closing summary panel ("Nói gọn" / "Nói bằng hình ảnh") in a tinted box
  // with the accent rule down its left edge — the same shape the app shows — so a reader can see at
  // a glance that it restates the section above rather than adding to it.
  function renderSectionHtml(body) {
    var lines = sectionLines(body);
    if (!lines.length) return "";
    var parts = [];
    var bullets = [];
    var panel = null; // the rows of the open summary panel, once its "◆" label has been seen
    var deep = false; // are the pending bullets under a "▹" detail sub-heading?
    function flush() {
      if (!bullets.length) return;
      var style = deep
        ? 'margin:2px 0 12px 22px;padding-left:22px;border-left:2px solid #ece5d3;'
        : 'margin:6px 0 14px;padding-left:22px;';
      var color = deep ? "#4a4636" : "#2a2833";
      parts.push('<ul style="' + style + '">' +
        bullets.map(function (b) {
          return '<li style="font-size:15px;line-height:1.6;color:' + color + ';margin:0 0 7px;">' + escapeHtml(b) + "</li>";
        }).join("") + "</ul>");
      bullets = [];
    }
    function flushPanel() {
      if (!panel) return;
      parts.push('<div style="margin:10px 0 16px;padding:11px 15px 13px;background:#faf3e0;' +
        'border-left:3px solid #b8860b;border-radius:0 8px 8px 0;">' + panel.join("") + "</div>");
      panel = null;
    }
    function openPanel(label) {
      flush();
      flushPanel();
      panel = ['<p style="margin:0 0 7px;font-size:15px;font-weight:700;color:#b8860b;">' +
        escapeHtml(label) + "</p>"];
    }
    lines.forEach(function (line) {
      var mark = line.charAt(0);
      var text = line.slice(1).trim();
      if (mark === MARK_PANEL) {
        openPanel(text);
      } else if (panel && mark === MARK_PANEL_HEAD) {
        panel.push('<p style="margin:12px 0 4px;font-size:15px;font-weight:600;color:#4a4636;line-height:1.55;">' +
          escapeHtml(text) + "</p>");
      } else if (panel && mark === MARK_PANEL_LINE) {
        panel.push('<p style="margin:0 0 6px;font-size:15px;line-height:1.65;color:#2a2833;">' +
          escapeHtml(text) + "</p>");
      } else if (panel && mark === MARK_PANEL_ITEM) {
        panel.push('<p style="margin:0 0 6px;font-size:15px;line-height:1.65;color:#2a2833;">' +
          '<span style="color:#b8860b;">–</span> ' + escapeHtml(text) + "</p>");
      } else if (mark === "\u25B8") { // ▸ section sub-heading
        flush();
        flushPanel();
        deep = false;
        parts.push('<p style="font-size:15px;font-weight:600;color:#4a4636;margin:16px 0 4px;">' +
          escapeHtml(text) + "</p>");
      } else if (mark === "\u25B9") { // ▹ detail sub-heading, nested one level deeper
        flush();
        flushPanel();
        deep = true;
        parts.push('<p style="font-size:14px;font-weight:600;color:#6b6658;margin:10px 0 3px 22px;">' +
          escapeHtml(text) + "</p>");
      } else {
        // A stray panel row with no panel open (a marker that survived an older cached page) is
        // still content: it falls through to an ordinary bullet rather than being dropped.
        flushPanel();
        bullets.push(PANEL_MARKS.indexOf(mark) >= 0 ? text : line);
      }
    });
    flush();
    flushPanel();
    return parts.join("\n");
  }

  // The plain-text twin of the above: "▸" sub-headings upper-cased, "▹" detail sub-headings indented
  // (not upper-cased) to read as nested, and paragraphs as "• " bullets — indented further under a
  // detail sub-heading. The summary panel keeps a left bar down every one of its rows, which is as
  // close as plain text gets to the tinted box, so the block still reads as a restatement.
  function renderSectionText(body) {
    var out = [];
    var deep = false;
    var panel = false;
    sectionLines(body).forEach(function (line) {
      var mark = line.charAt(0);
      var text = line.slice(1).trim();
      if (mark === MARK_PANEL) {
        panel = true;
        out.push("\n\u258C " + text.toUpperCase());
      } else if (panel && mark === MARK_PANEL_HEAD) {
        out.push("\u258C");
        out.push("\u258C " + text);
      } else if (panel && mark === MARK_PANEL_LINE) {
        out.push("\u258C " + text);
      } else if (panel && mark === MARK_PANEL_ITEM) {
        out.push("\u258C \u2013 " + text);
      } else if (mark === "\u25B8") {
        panel = false;
        deep = false;
        out.push("\n" + text.toUpperCase());
      } else if (mark === "\u25B9") {
        panel = false;
        deep = true;
        out.push("\n  " + text);
      } else {
        panel = false;
        out.push((deep ? "    \u2022 " : "\u2022 ") +
          (PANEL_MARKS.indexOf(mark) >= 0 ? text : line));
      }
    });
    return out.join("\n");
  }

  // Assemble the email HTML + plain text from the ticked sections and the current chart metadata.
  function buildShareEmail(selected, includeChart, note) {
    var md = birthMetadata();
    var who = md.day + "/" + md.month + "/" + md.year;
    var subject = tp("share.subject", { who: who });
    var birthLine = t("share.emailBirth") + ": " + md.genderLabel + " · " +
      md.day + "/" + md.month + "/" + md.year + " · " + md.hourLabel;

    var htmlParts = [];
    var textParts = [];
    htmlParts.push('<div style="font-family:\'Segoe UI\',system-ui,Arial,sans-serif;color:#1c1b22;max-width:640px;margin:0 auto;line-height:1.5;">');
    htmlParts.push('<h1 style="font-size:22px;color:#b8860b;margin:0 0 4px;">' + escapeHtml(t("share.emailTitle")) + "</h1>");
    htmlParts.push('<p style="margin:0 0 16px;color:#6b6658;font-size:14px;">' + escapeHtml(birthLine) + "</p>");
    textParts.push(t("share.emailTitle"));
    textParts.push(birthLine);

    if (note) {
      htmlParts.push('<div style="margin:0 0 18px;padding:10px 14px;background:#faf3e0;border-left:3px solid #b8860b;border-radius:4px;">' +
        '<b style="color:#b8860b;">' + escapeHtml(t("share.emailNote")) + "</b><br>" + escapeHtml(note).replace(/\n/g, "<br>") + "</div>");
      textParts.push("\n" + t("share.emailNote") + ": " + note);
    }

    selected.forEach(function (sec) {
      if (sec.isChart) return; // the chart travels as an attachment, noted at the end
      var body = sec.getText();
      if (!body) return;
      htmlParts.push('<h2 style="font-size:18px;color:#b8860b;margin:26px 0 10px;padding:7px 0 7px 12px;border-left:4px solid #d4a017;background:#faf6ec;border-radius:0 4px 4px 0;">' + escapeHtml(sec.title) + "</h2>");
      htmlParts.push(renderSectionHtml(body));
      textParts.push("\n" + sec.title.toUpperCase());
      textParts.push(renderSectionText(body));
    });

    if (includeChart) {
      htmlParts.push('<p style="margin:18px 0 0;color:#6b6658;font-size:13px;font-style:italic;">' + escapeHtml(t("share.emailChartNote")) + "</p>");
      textParts.push("\n" + t("share.emailChartNote"));
    }

    htmlParts.push('<hr style="border:none;border-top:1px solid #ece5d3;margin:22px 0 8px;">');
    htmlParts.push('<p style="color:#a49f90;font-size:12px;margin:0;">' + escapeHtml(t("share.emailFrom")) + "</p>");
    htmlParts.push("</div>");
    textParts.push("\n— " + t("share.emailFrom"));

    return { subject: subject, html: htmlParts.join("\n"), text: textParts.join("\n") };
  }

  // A stable identity for the chart currently on screen, so the share-email status can be tied to
  // it. A loaded saved chart is keyed by its id; a freshly cast chart by its birth inputs (which are
  // language-independent, so an EN/VI re-render of the *same* chart keeps the same key and its
  // status). Switching to any other chart yields a different key, which clears a stale status.
  function currentShareKey() {
    if (state.loadedSavedId) return "saved:" + state.loadedSavedId;
    var b = state.birth;
    if (b) return "birth:" + [b.year, b.month, b.day, b.hour, b.gender, b.calendar, b.leap].join("|");
    return "";
  }

  function clearShareStatus() {
    var el = $("fr-share-status");
    state.shareStatusKey = null;
    if (!el) return;
    el.textContent = "";
    el.hidden = true;
    el.classList.remove("fr-share-err");
  }

  function setShareStatus(msg, isErr) {
    var el = $("fr-share-status");
    if (!el) return;
    el.textContent = msg;
    el.hidden = false;
    el.classList.toggle("fr-share-err", !!isErr);
    // Stamp the status with the chart it refers to, so it is dropped once a different chart is shown.
    state.shareStatusKey = currentShareKey();
  }

  var EMAIL_RE = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

  function sendShareEmail() {
    var toInput = $("fr-share-to");
    var to = (toInput.value || "").trim();
    if (!EMAIL_RE.test(to)) { setShareStatus(t("share.badEmail"), true); toInput.focus(); return; }

    var picked = pickedSections("fr-share-sections");
    if (!picked.selected.length) { setShareStatus(t("share.noSection"), true); return; }

    var payload = buildShareEmail(picked.selected, picked.includeChart, ($("fr-share-note").value || "").trim());
    var chart = picked.includeChart ? chartToPng() : null;

    var btn = $("fr-share-send");
    setButtonLoading(btn, true);
    setShareStatus(t("share.sending"), false);

    postJSON("/api/share-email", {
      to: to,
      subject: payload.subject,
      html: payload.html,
      text: payload.text,
      chart: chart || undefined,
      lang: lang,
    }, { timeoutMs: 60000 }).then(function (res) {
      setButtonLoading(btn, false);
      if (res.ok && res.data && res.data.ok) {
        setShareStatus(tp("share.sent", { to: to }), false);
      } else {
        setShareStatus((res.data && res.data.message) || t("share.fail"), true);
      }
    }).catch(function () {
      setButtonLoading(btn, false);
      setShareStatus(t("share.fail"), true);
    });
  }

  function initShare() {
    var btn = $("fr-share-send");
    if (btn) btn.addEventListener("click", sendShareEmail);
  }

  // --- Step 3b: export the same picked sections as a PDF file ------------
  //
  // Deliberately the email's twin: the same section picker, the same section text, and the same
  // sectionLines() structuring — so a PDF and an emailed reading are one document in two skins, and
  // a change to how a reading is shaped reaches both. Only the drawing differs, and that happens
  // server-side (`fate_reader/pdf.py`), because a PDF needs an embedded Unicode font to render
  // "Thiên Đồng (Đắc)" at all and shipping one to the browser costs far more than posting the text.

  function refreshPdfSections() {
    if (state.pdfStatusKey !== null && state.pdfStatusKey !== currentShareKey()) clearPdfStatus();
    dropStalePdfFile();
    fillSectionPicker($("fr-pdf-sections"));
    syncPdfSelectAll();
  }

  // The "select all" box reflects the picker (all / none / mixed) and drives it when clicked.
  function syncPdfSelectAll() {
    var all = $("fr-pdf-all");
    var host = $("fr-pdf-sections");
    if (!all || !host) return;
    var boxes = host.querySelectorAll("input[type=checkbox]");
    var on = 0;
    for (var i = 0; i < boxes.length; i++) if (boxes[i].checked) on++;
    all.checked = boxes.length > 0 && on === boxes.length;
    all.indeterminate = on > 0 && on < boxes.length;
  }

  function togglePdfAll() {
    var all = $("fr-pdf-all");
    var host = $("fr-pdf-sections");
    if (!all || !host) return;
    var boxes = host.querySelectorAll("input[type=checkbox]");
    for (var i = 0; i < boxes.length; i++) boxes[i].checked = all.checked;
    all.indeterminate = false;
  }

  function clearPdfStatus() {
    var el = $("fr-pdf-status");
    state.pdfStatusKey = null;
    if (!el) return;
    el.textContent = "";
    el.hidden = true;
    el.classList.remove("fr-share-err");
  }

  function setPdfStatus(msg, isErr) {
    var el = $("fr-pdf-status");
    if (!el) return;
    el.textContent = msg;
    el.hidden = false;
    el.classList.toggle("fr-share-err", !!isErr);
    state.pdfStatusKey = currentShareKey();
  }

  // The document description the server draws: title, birth line, optional note, and one entry per
  // ticked section carrying its rows exactly as the email's HTML/plain-text renderers receive them.
  function buildPdfDoc(selected, note) {
    var md = birthMetadata();
    var sections = [];
    selected.forEach(function (sec) {
      if (sec.isChart) return; // the chart travels as an image, drawn on its own page
      var body = sec.getText();
      if (!body) return;
      sections.push({ title: sec.title, lines: sectionLines(body) });
    });
    return {
      title: t("share.emailTitle"),
      subtitle: t("share.emailBirth") + ": " + md.genderLabel + " · " +
        md.day + "/" + md.month + "/" + md.year + " · " + md.hourLabel,
      note: note,
      noteLabel: t("share.emailNote"),
      // No footer is sent: the PDF's running footer is the server's fixed confidentiality marking
      // (pdf.FOOTER_TEXT). The emailed version keeps its own "sent from" line — only the file is marked.
      chartCaption: t("share.sec.chart"),
      sections: sections,
      lang: lang,
    };
  }

  function pdfFileName() {
    var md = birthMetadata();
    return "fate-reader-" + md.year + "-" + pad(md.month) + "-" + pad(md.day) + ".pdf";
  }

  function saveBlob(blob, name) {
    var url = URL.createObjectURL(blob);
    var a = document.createElement("a");
    a.href = url;
    a.download = name;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    setTimeout(function () { URL.revokeObjectURL(url); }, 1000);
  }

  // --- Sharing the file itself, not a link to it -------------------------
  //
  // The download path above is the wrong one on a phone. `a.download` on a `blob:` URL leaves iOS
  // holding a *URL*, so tapping its share button shares `blob:https://appbunker.org/<uuid>` as text
  // — an identifier that only means anything inside the tab that minted it. Slack and WhatsApp
  // dutifully fetch it, get the app shell back instead of a PDF, and the recipient opens a
  // few-hundred-byte blank page. Web Share Level 2 hands over the *bytes*: `navigator.share({files})`
  // gives the messaging app a real attachment, and passing no `text`/`url` alongside it means no
  // stray link travels with the file.

  function makePdfFile(blob, name) {
    try {
      return new File([blob], name, { type: "application/pdf" });
    } catch (err) {
      return null; // no File constructor — the download fallback still works
    }
  }

  // True only where the platform will actually take a PDF: iOS Safari 15+, Android Chrome. Desktop
  // browsers mostly refuse, and there the download was always the better answer anyway.
  function canSharePdf(file) {
    if (!file || !navigator.share || !navigator.canShare) return false;
    try {
      return !!navigator.canShare({ files: [file] });
    } catch (err) {
      return false;
    }
  }

  function showPdfActions(on) {
    var share = $("fr-pdf-share");
    var dl = $("fr-pdf-download");
    if (share) share.hidden = !on;
    if (dl) dl.hidden = !on;
  }

  // A generated file belongs to the chart it was made from. Once a different chart is on screen it
  // is stale, so it is dropped rather than shared as if it were the reading being looked at.
  function dropStalePdfFile() {
    if (state.pdfFile && state.pdfFile.key !== currentShareKey()) {
      state.pdfFile = null;
      showPdfActions(false);
    }
  }

  // `auto` marks the attempt made straight after generating, which iOS may refuse because the tap
  // that started it is several seconds and one round trip ago. That is not a failure worth showing:
  // the Share button is on screen by then, and one deliberate tap always works.
  function sharePdf(auto) {
    dropStalePdfFile();
    var entry = state.pdfFile;
    if (!entry || !entry.file) return;
    var attempt;
    try {
      attempt = navigator.share({ files: [entry.file] });
    } catch (err) {
      attempt = Promise.reject(err);
    }
    attempt.then(function () {
      setPdfStatus(t("pdf.shared"), false);
    }).catch(function (err) {
      if (auto || (err && err.name === "AbortError")) {
        // Refused for want of a fresh gesture, or the reader closed the sheet. Either way the file
        // is ready and the button is waiting.
        setPdfStatus(t("pdf.ready"), false);
        return;
      }
      saveBlob(entry.file, entry.file.name || pdfFileName());
      setPdfStatus(t("pdf.shareFail"), true);
    });
  }

  function downloadPdf() {
    dropStalePdfFile();
    var entry = state.pdfFile;
    if (!entry || !entry.file) return;
    saveBlob(entry.file, entry.file.name || pdfFileName());
    setPdfStatus(t("pdf.saved"), false);
  }

  function exportPdf() {
    var picked = pickedSections("fr-pdf-sections");
    if (!picked.selected.length) { setPdfStatus(t("pdf.noSection"), true); return; }

    var doc = buildPdfDoc(picked.selected, ($("fr-pdf-note").value || "").trim());
    if (!doc.sections.length && !picked.includeChart) { setPdfStatus(t("pdf.noSection"), true); return; }
    if (picked.includeChart) doc.chart = chartToPng() || undefined;
    // The chart itself travels with the document so the server can check the assembled reading as a
    // whole: each section was validated when it was generated, but "the same fact rendered two ways
    // on two pages" is a contradiction that only exists once the pages sit in one file.
    if (state.chart) doc.chartData = state.chart;

    var btn = $("fr-pdf-export");
    setButtonLoading(btn, true);
    setPdfStatus(t("pdf.making"), false);
    state.pdfFile = null;
    showPdfActions(false);

    // A binary response, so this cannot go through postJSON: the body is the file itself, and an
    // error still arrives as JSON, which is what the ok check separates.
    fetch(BASE + "/api/export-pdf", {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(doc),
    }).then(function (r) {
      if (!r.ok) {
        return r.json().catch(function () { return {}; }).then(function (d) {
          throw new Error(d.message || t("pdf.fail"));
        });
      }
      return r.blob();
    }).then(function (blob) {
      setButtonLoading(btn, false);
      var name = pdfFileName();
      var file = makePdfFile(blob, name);
      if (canSharePdf(file)) {
        state.pdfFile = { file: file, key: currentShareKey() };
        showPdfActions(true);
        setPdfStatus(t("pdf.ready"), false);
        sharePdf(true); // one tap where the browser still counts the export tap as the gesture
        return;
      }
      saveBlob(blob, name);
      setPdfStatus(t("pdf.saved"), false);
    }).catch(function (err) {
      setButtonLoading(btn, false);
      setPdfStatus((err && err.message) || t("pdf.fail"), true);
    });
  }

  function initPdf() {
    var btn = $("fr-pdf-export");
    if (btn) btn.addEventListener("click", exportPdf);
    var share = $("fr-pdf-share");
    if (share) share.addEventListener("click", function () { sharePdf(false); });
    var dl = $("fr-pdf-download");
    if (dl) dl.addEventListener("click", downloadPdf);
    var all = $("fr-pdf-all");
    if (all) all.addEventListener("change", togglePdfAll);
    var host = $("fr-pdf-sections");
    if (host) host.addEventListener("change", syncPdfSelectAll);
  }

  // --- AI readings & chat ------------------------------------------------

  function loadConfig() {
    fetch(BASE + "/config").then(function (r) { return r.json(); }).then(function (cfg) {
      state.aiEnabled = !!cfg.ai;
      // Which report pipeline the SERVER says is authoritative. Read, never derived: the client is
      // told, and a browser that recomputed this would be a second pipeline selector waiting to
      // disagree with the first. Absent or unrecognised means the old report, which is what every
      // page did before the route authority existed.
      var comp = cfg.reportComposition || {};
      state.reportFramework = comp.activePipeline === "NEW_FRAMEWORK_V1"
        ? "NEW_FRAMEWORK_V1" : "OLD_REPORT";
      applyReportAuthority();
      // How the summary layer is split into progressively-loaded groups. Server-owned, so adding an
      // aspect never needs a matching edit here; DEFAULT_ASPECT_GROUPS covers a failed /config.
      if (Array.isArray(cfg.aspectGroups) && cfg.aspectGroups.length) {
        state.aspectGroups = cfg.aspectGroups.filter(function (g) { return Array.isArray(g) && g.length; });
      }
      state.saveEnabled = !!cfg.save;
      state.emailEnabled = !!cfg.email;
      var sharePanel = $("fr-share-panel");
      if (sharePanel) sharePanel.hidden = !state.emailEnabled;
      if (state.emailEnabled) refreshShareSections();
      // PDF export is independent of email: it needs only the server-side renderer, so losing ACS
      // hides the share panel and leaves this one working, and vice versa.
      state.pdfEnabled = !!cfg.pdf;
      var pdfPanel = $("fr-pdf-panel");
      if (pdfPanel) pdfPanel.hidden = !state.pdfEnabled;
      if (state.pdfEnabled) refreshPdfSections();
      state.voiceAzure = !!cfg.voice;
      state.speechSdkUrl = cfg.speechSdk || "";
      // The chat mic is usable if either the Azure path (config.voice) or the browser recogniser is
      // available; hide it only when neither exists.
      var cv = $("fr-chat-voice");
      if (cv) cv.hidden = !(state.voiceAzure || SR);
      toggleAiControls();
      refreshAuth();
    }).catch(function () {});
  }

  // --- Route authority: the server chooses the pipeline, the page renders it ----------------

  // Show the pipeline the server named, and hide the panels that belong to the other one. Under
  // OLD_REPORT this does nothing at all — the report panel stays hidden and empty and every existing
  // panel keeps its markup, so a page on the old pipeline is byte-for-byte the page that shipped
  // before this function existed.
  function applyReportAuthority() {
    var isNew = state.reportFramework === "NEW_FRAMEWORK_V1";
    var panel = $("fr-report-panel");
    if (panel) panel.hidden = !isNew;
    // The old pipeline's own panels are the old *report*, not chrome, so under NEW they go: a page
    // showing both would be two reports, and the reader could not tell which one was authoritative.
    var aspects = $("fr-aspects-panel");
    if (aspects) aspects.hidden = isNew;
    var daivan = $("fr-daivan-panel");
    if (daivan) daivan.hidden = isNew;
    var stamp = $("fr-report-framework");
    if (stamp) stamp.textContent = isNew ? state.reportFramework : "";
    if (isNew && state.chart) loadAuthoritativeReport();
  }

  // Fetch and render the authoritative report. Only ever called when the server said NEW: under OLD
  // there is no server-side document to fetch, and asking for one anyway would be the client
  // shopping for a pipeline.
  function loadAuthoritativeReport() {
    if (state.reportFramework !== "NEW_FRAMEWORK_V1" || !state.chart) return;
    var host = $("fr-report");
    var err = $("fr-report-error");
    if (!host) return;
    if (err) { err.hidden = true; err.textContent = ""; }
    host.textContent = t("panel.report.loading");
    postJSON("/api/report", { chart: state.chart, lang: lang })
      .then(function (res) {
        if (!res.ok) throw new Error((res.data && res.data.message) || t("panel.report.fail"));
        renderAuthoritativeReport(res.data || {});
      })
      .catch(function (e) {
        // Fails closed, exactly like the server: no silent redraw of the old panels, because a page
        // that quietly returns to OLD while the flag says NEW is the failure this whole change is
        // about. The operator rolls the flag back; the reader sees an honest error until they do.
        host.textContent = "";
        if (err) { err.textContent = (e && e.message) || t("panel.report.fail"); err.hidden = false; }
      });
  }

  function renderAuthoritativeReport(doc) {
    var host = $("fr-report");
    if (!host) return;
    host.textContent = "";
    var stamp = $("fr-report-framework");
    if (stamp) stamp.textContent = doc.framework || state.reportFramework;
    var legend = doc.legend || [];
    if (legend.length) host.appendChild(reportBlock("", legend, "fr-report-legend"));
    (doc.sections || []).forEach(function (section) {
      host.appendChild(reportBlock(section.title || section.id || "", section.lines || [],
                                   "fr-report-section"));
    });
  }

  // The rendered report as plain text, for the share/PDF pickers.
  function reportText(host) {
    var out = [];
    var nodes = host.querySelectorAll(".fr-report-h, .fr-report-line");
    for (var i = 0; i < nodes.length; i++) out.push(nodes[i].textContent || "");
    return out.join("\n");
  }

  function reportBlock(title, lines, className) {
    var box = document.createElement("div");
    box.className = className;
    if (title) {
      var h = document.createElement("h3");
      h.className = "fr-report-h";
      h.textContent = title;
      box.appendChild(h);
    }
    lines.forEach(function (line) {
      var p = document.createElement("p");
      p.className = "fr-report-line";
      p.textContent = line;
      box.appendChild(p);
    });
    return box;
  }

  // --- Accounts & saved charts -------------------------------------------

  function reqJSON(method, path, body) {
    var opts = { method: method, credentials: "same-origin", headers: {} };
    if (body !== undefined) {
      opts.headers["Content-Type"] = "application/json";
      opts.body = JSON.stringify(body);
    }
    return fetch(BASE + path, opts).then(function (r) {
      return r.json().then(function (data) {
        return { ok: r.ok, status: r.status, data: data };
      }, function () { return { ok: r.ok, status: r.status, data: {} }; });
    });
  }

  // Learn whether the visitor is signed in, then refresh the save UI and their saved-charts list.
  function refreshAuth() {
    if (!state.saveEnabled) { updateSaveUI(); return; }
    fetch("/auth/me", { credentials: "same-origin" }).then(function (r) { return r.json(); })
      .then(function (me) {
        state.authed = !!(me && me.authenticated);
        updateSaveUI();
        loadSavedList();
        loadCompareTargets();
        restorePending();
      })
      .catch(function () { state.authed = false; updateSaveUI(); });
  }

  // Show the right half of the save panel: nothing when saving is off, a sign-in prompt when signed
  // out, the name+save form for an unsaved chart, or — when the chart on screen is already a saved
  // chart — its current name with rename/delete options (mirroring the home-screen saved list).
  // Only visible on the chart step with a chart present.
  function updateSaveUI() {
    var panel = $("fr-save-panel");
    if (!panel) { updateCompareUI(); return; }
    var onChart = state.chart && !$("fr-step-chart").hidden;
    if (!state.saveEnabled || !onChart) { panel.hidden = true; updateCompareUI(); return; }
    panel.hidden = false;
    var isSaved = !!(state.authed && state.loadedSavedId);
    $("fr-save-signin").hidden = state.authed;
    $("fr-save-form").hidden = !state.authed || isSaved;
    var current = $("fr-save-current");
    if (current) current.hidden = !isSaved;
    var title = $("fr-save-title");
    if (title) title.textContent = isSaved ? t("save.currentTitle") : t("panel.save.title");
    if (isSaved) {
      var nameEl = $("fr-save-current-name");
      if (nameEl) nameEl.textContent = state.loadedSavedName || "";
    }
    if (state.authed && !isSaved) setSaveStatus("", false);
    updateCompareUI();
  }

  function setSaveStatus(msg, isErr) {
    var el = $("fr-save-status");
    if (!el) return;
    if (!msg) { el.hidden = true; el.textContent = ""; return; }
    el.textContent = msg;
    el.hidden = false;
    el.classList.toggle("fr-save-err", !!isErr);
  }

  function loadSavedList() {
    if (!state.saveEnabled || !state.authed) { state.savedCharts = []; renderSaved(); return; }
    reqJSON("GET", "/api/saved?lang=" + lang).then(function (res) {
      state.savedCharts = (res.ok && res.data && res.data.charts) ? res.data.charts : [];
      renderSaved();
    }).catch(function () { state.savedCharts = []; renderSaved(); });
  }

  // Diacritic-insensitive, case-insensitive key so "Hằng" matches a typed "hang" — Vietnamese names
  // are routinely searched without tone marks.
  function foldText(s) {
    s = String(s == null ? "" : s).toLowerCase();
    try { s = s.normalize("NFD").replace(/[\u0300-\u036f]/g, ""); } catch (e) { /* older engine */ }
    return s.replace(/đ/g, "d");
  }

  function filteredSavedCharts() {
    var q = foldText(state.savedFilter).trim();
    if (!q) return state.savedCharts.slice();
    return state.savedCharts.filter(function (item) {
      return foldText(item && item.name).indexOf(q) !== -1;
    });
  }

  // The single entry point that decides the whole saved-charts view: the section hides entirely when
  // nothing is saved, otherwise it shows the filter box, the matching rows, and a "no match" note when
  // the query excludes everything (distinct from having no saved charts at all).
  function renderSaved() {
    var wrap = $("fr-saved-input");
    if (!wrap) return;
    var filterRow = $("fr-saved-filter-row");
    var clearBtn = $("fr-saved-filter-clear");
    var noMatch = $("fr-saved-nomatch");
    var pager = $("fr-saved-pager");
    var total = state.savedCharts ? state.savedCharts.length : 0;
    if (!total) {
      wrap.hidden = true;
      renderSavedList([]);
      if (noMatch) noMatch.hidden = true;
      if (filterRow) filterRow.hidden = true;
      if (pager) pager.hidden = true;
      return;
    }
    wrap.hidden = false;
    if (filterRow) filterRow.hidden = false;
    var hasQuery = !!(state.savedFilter && state.savedFilter.trim());
    if (clearBtn) clearBtn.hidden = !hasQuery;
    var items = filteredSavedCharts();
    var pages = Math.max(1, Math.ceil(items.length / SAVED_PAGE_SIZE));
    if (state.savedPage > pages) state.savedPage = pages;
    if (state.savedPage < 1) state.savedPage = 1;
    var startIdx = (state.savedPage - 1) * SAVED_PAGE_SIZE;
    renderSavedList(items.slice(startIdx, startIdx + SAVED_PAGE_SIZE));
    if (noMatch) noMatch.hidden = items.length !== 0;
    renderSavedPager(items.length, pages);
  }

  // The pager only appears when the filtered set spills past a single page. It reports the current
  // page and disables the edge buttons so a user can't step off either end.
  function renderSavedPager(count, pages) {
    var pager = $("fr-saved-pager");
    if (!pager) return;
    if (count <= SAVED_PAGE_SIZE) {
      pager.hidden = true;
      return;
    }
    pager.hidden = false;
    var info = $("fr-saved-pageinfo");
    if (info) {
      info.textContent = t("saved.pageInfo")
        .replace("{page}", String(state.savedPage))
        .replace("{pages}", String(pages));
    }
    var prev = $("fr-saved-prev");
    var next = $("fr-saved-next");
    if (prev) prev.disabled = state.savedPage <= 1;
    if (next) next.disabled = state.savedPage >= pages;
  }

  function renderSavedList(items) {
    var list = $("fr-saved-list");
    if (!list) return;
    list.innerHTML = "";
    if (!items || !items.length) return;
    items.forEach(function (item) {
      var li = document.createElement("li");
      li.className = "fr-saved-item";
      var meta = document.createElement("div");
      meta.className = "fr-saved-meta";
      var nameEl = document.createElement("span");
      nameEl.className = "fr-saved-name";
      nameEl.textContent = item.name || "—";
      meta.appendChild(nameEl);
      if (item.createdAt) {
        var dateEl = document.createElement("span");
        dateEl.className = "fr-saved-date";
        dateEl.textContent = formatSavedDate(item.createdAt);
        meta.appendChild(dateEl);
      }
      var actions = document.createElement("div");
      actions.className = "fr-saved-actions";
      var openBtn = document.createElement("button");
      openBtn.type = "button";
      openBtn.className = "fr-btn fr-btn-primary fr-btn-sm";
      openBtn.textContent = t("saved.load");
      openBtn.addEventListener("click", function () { loadSavedChart(item.id); });
      var renameBtn = document.createElement("button");
      renameBtn.type = "button";
      renameBtn.className = "fr-btn fr-btn-ghost fr-btn-sm";
      renameBtn.textContent = t("saved.rename");
      renameBtn.addEventListener("click", function () { renameSavedChart(item.id, item.name); });
      var delBtn = document.createElement("button");
      delBtn.type = "button";
      delBtn.className = "fr-btn fr-btn-ghost fr-btn-sm";
      delBtn.textContent = t("saved.delete");
      delBtn.addEventListener("click", function () { deleteSavedChart(item.id); });
      actions.appendChild(openBtn);
      actions.appendChild(renameBtn);
      actions.appendChild(delBtn);
      li.appendChild(meta);
      li.appendChild(actions);
      list.appendChild(li);
    });
  }

  function formatSavedDate(iso) {
    try {
      var d = new Date(iso);
      if (isNaN(d.getTime())) return "";
      return d.toLocaleDateString(lang === "en" ? "en-US" : "vi-VN");
    } catch (e) { return ""; }
  }

  function loadSavedChart(id) {
    reqJSON("GET", "/api/saved/" + encodeURIComponent(id) + "?lang=" + lang).then(function (res) {
      if (!res.ok || !res.data || !res.data.chart || !res.data.birth) {
        alertSaved(t("saved.loadFail"));
        return;
      }
      var birth = res.data.birth;
      var storedChart = res.data.chart;
      var savedName = res.data.name || "";
      var progress = res.data.progress;

      function apply(chart) {
        state.birth = birth;
        state.chart = chart;
        state.loadedSavedId = id;
        state.loadedSavedName = savedName;
        state.chatHistory = [];
        clearCompareResult();
        renderChart();
        show("chart");
        // Resume the reading where they left off: replay the sections they had already opened.
        restoreProgress(progress);
      }

      // Re-cast from the stored birth data so the chart always reflects the *current* engine, not the
      // snapshot taken when it was first saved. Chart maths is pure and server-side, so a corrected
      // placement (e.g. the sao-chủ-Thân or độ-sáng tables) reaches an already-saved profile the
      // moment it is re-opened, instead of the reader forever seeing the stale figures the AI reading
      // was built on. Casting is idempotent and normally sub-second; if it fails for any reason we
      // fall back to the saved snapshot, so a saved chart still opens even offline.
      postJSON("/api/chart", Object.assign({ lang: lang }, birth), { timeoutMs: 8000 })
        .then(function (cast) {
          apply(cast && cast.ok && cast.data && cast.data.chart ? cast.data.chart : storedChart);
        })
        .catch(function () { apply(storedChart); });
    }).catch(function () { alertSaved(t("saved.loadFail")); });
  }

  function deleteSavedChart(id) {
    if (!window.confirm(t("saved.deleteConfirm"))) return;
    reqJSON("DELETE", "/api/saved/" + encodeURIComponent(id) + "?lang=" + lang).then(function () {
      if (id === state.loadedSavedId) {
        // The chart still on screen is no longer a saved chart: revert the panel to the save form.
        state.loadedSavedId = null;
        state.loadedSavedName = null;
        // Same chart on screen — keep any share status attached to it across the id change.
        if (state.shareStatusKey !== null) state.shareStatusKey = currentShareKey();
        if (state.pdfStatusKey !== null) state.pdfStatusKey = currentShareKey();
        if (state.pdfFile) state.pdfFile.key = currentShareKey();
        updateSaveUI();
      }
      loadSavedList();
      loadCompareTargets();
    }).catch(function () { loadSavedList(); loadCompareTargets(); });
  }

  function renameSavedChart(id, current) {
    var next;
    try { next = window.prompt(t("saved.renamePrompt"), current || ""); }
    catch (e) { next = null; }
    if (next === null) return;  // cancelled
    next = (next || "").trim();
    if (!next || next === (current || "")) return;  // empty or unchanged: nothing to do
    reqJSON("PATCH", "/api/saved/" + encodeURIComponent(id), { name: next, lang: lang })
      .then(function (res) {
        if (!res.ok) { alertSaved((res.data && res.data.message) || t("saved.renameFail")); return; }
        if (id === state.loadedSavedId) {
          state.loadedSavedName = next;
          updateSaveUI();
        }
        loadSavedList();
        loadCompareTargets();
      }).catch(function () { alertSaved(t("saved.renameFail")); });
  }

  function alertSaved(msg) {
    // A saved-list load/delete happens on the input step, which has no dedicated status line, so a
    // simple alert is the honest, unobtrusive feedback here.
    try { window.alert(msg); } catch (e) { /* ignore */ }
  }

  // Stash the current chart so it survives the top-level sign-in navigation (which reloads the page
  // and drops in-memory state), then break out of any launcher iframe to Google's sign-in.
  function stashPendingAndSignIn() {
    if (state.birth && state.chart) {
      try {
        window.localStorage.setItem(PENDING_KEY, JSON.stringify({
          birth: state.birth,
          chart: state.chart,
          name: $("fr-save-name") ? $("fr-save-name").value : "",
        }));
      } catch (e) { /* ignore */ }
    }
    var url = "/auth/login?next=" + encodeURIComponent(BASE + "/");
    try { window.top.location.href = url; } catch (e) { window.location.href = url; }
  }

  // On returning from sign-in, re-open the chart the user was about to save and prefill its name.
  function restorePending() {
    if (!state.authed) return;
    var raw;
    try { raw = window.localStorage.getItem(PENDING_KEY); } catch (e) { raw = null; }
    if (!raw) return;
    try { window.localStorage.removeItem(PENDING_KEY); } catch (e) { /* ignore */ }
    var pending;
    try { pending = JSON.parse(raw); } catch (e) { return; }
    if (!pending || !pending.birth || !pending.chart) return;
    state.birth = pending.birth;
    state.chart = pending.chart;
    state.chatHistory = [];
    renderChart();
    show("chart");
    if (pending.name && $("fr-save-name")) $("fr-save-name").value = pending.name;
  }

  function saveCurrentChart() {
    if (!state.chart || !state.birth) return;
    var nameEl = $("fr-save-name");
    var name = (nameEl.value || "").trim();
    if (!name) { setSaveStatus(t("save.needName"), true); nameEl.focus(); return; }
    var btn = $("fr-save-btn");
    setButtonLoading(btn, true);
    setSaveStatus(t("save.saving"), false);
    reqJSON("POST", "/api/saved", {
      name: name, birth: state.birth, chart: state.chart, lang: lang,
    }).then(function (res) {
      setButtonLoading(btn, false);
      if (!res.ok) {
        setSaveStatus((res.data && res.data.message) || t("save.fail"), true);
        return;
      }
      setSaveStatus(t("save.saved"), false);
      nameEl.value = "";
      // This chart is now a saved profile: adopt its id so any sections the reader has already
      // opened (and anything they open next) are tracked, and persist the current progress now.
      if (res.data && res.data.id) {
        state.loadedSavedId = res.data.id;
        state.loadedSavedName = name;
        // The chart on screen is unchanged, only its identity became a saved id. Keep any share
        // status attached to it (rather than letting the id flip look like a chart switch).
        if (state.shareStatusKey !== null) state.shareStatusKey = currentShareKey();
        if (state.pdfStatusKey !== null) state.pdfStatusKey = currentShareKey();
        if (state.pdfFile) state.pdfFile.key = currentShareKey();
        updateSaveUI();
        saveProgressNow();
      }
      loadSavedList();
      loadCompareTargets();
    }).catch(function () {
      setButtonLoading(btn, false);
      setSaveStatus(t("save.fail"), true);
    });
  }

  function initSave() {
    var login = $("fr-save-login");
    if (login) login.addEventListener("click", function (e) {
      e.preventDefault();
      stashPendingAndSignIn();
    });
    var btn = $("fr-save-btn");
    if (btn) btn.addEventListener("click", saveCurrentChart);
    var renameBtn = $("fr-save-current-rename");
    if (renameBtn) renameBtn.addEventListener("click", function () {
      if (state.loadedSavedId) renameSavedChart(state.loadedSavedId, state.loadedSavedName);
    });
    var delBtn = $("fr-save-current-delete");
    if (delBtn) delBtn.addEventListener("click", function () {
      if (state.loadedSavedId) deleteSavedChart(state.loadedSavedId);
    });
    var voice = $("fr-save-voice");
    if (!SR && voice) voice.hidden = true;
    if (voice) voice.addEventListener("click", function () {
      startVoice(voice, null, function (text) {
        var nm = (text || "").trim();
        if (nm && $("fr-save-name")) $("fr-save-name").value = nm;
      });
    });
  }

  // --- Compare with other users' charts ----------------------------------

  // The compare panel mirrors the save panel's gating: only on the chart step, only when accounts +
  // database are configured. Signed out shows a sign-in prompt; signed in shows the picker + result.
  function updateCompareUI() {
    var panel = $("fr-compare-panel");
    if (!panel) return;
    var onChart = state.chart && !$("fr-step-chart").hidden;
    if (!state.saveEnabled || !onChart) { panel.hidden = true; return; }
    panel.hidden = false;
    $("fr-compare-signin").hidden = state.authed;
    $("fr-compare-form").hidden = !state.authed;
    if (state.authed) {
      renderCompareOptions();
      setCompareStatus("", false);
    }
  }

  function setCompareStatus(msg, isErr) {
    var el = $("fr-compare-status");
    if (!el) return;
    if (!msg) { el.hidden = true; el.textContent = ""; return; }
    el.textContent = msg;
    el.hidden = false;
    el.classList.toggle("fr-compare-err", !!isErr);
  }

  function loadCompareTargets() {
    if (!state.saveEnabled || !state.authed) { state.compareTargets = []; renderCompareOptions(); return; }
    reqJSON("GET", "/api/compare-targets?lang=" + lang).then(function (res) {
      state.compareTargets = (res.ok && res.data && res.data.charts) ? res.data.charts : [];
      renderCompareOptions();
    }).catch(function () { state.compareTargets = []; renderCompareOptions(); });
  }

  // A readable label for a compare target: its name, and the birth year/gender so two similar
  // entries can be told apart. Only the caller's own charts are ever offered, so no owner is shown.
  function compareOptionLabel(item) {
    var name = (item && item.name) ? item.name : t("compare.optNoName");
    var bits = [];
    if (item && item.birthYear) bits.push(String(item.birthYear));
    if (item && item.gender) bits.push(genderLabel(item.gender));
    var tail = bits.length ? " (" + bits.join(", ") + ")" : "";
    return name + tail;
  }

  // Build the compare picker from the user's own saved charts (minus the one currently loaded,
  // which would only ever score 100% against itself). Charts saved by other accounts are never
  // listed or comparable — a user may only compare charts they created themselves.
  function renderCompareOptions() {
    var select = $("fr-compare-select");
    var empty = $("fr-compare-empty");
    var goBtn = $("fr-compare-btn");
    if (!select) return;
    var prev = select.value;
    select.innerHTML = "";
    var all = state.compareTargets || [];
    var own = [];
    all.forEach(function (item) {
      if (!item || !item.id) return;
      if (item.id === state.loadedSavedId) return;  // don't offer the chart against itself
      own.push(item);
    });

    own.forEach(function (item) {
      var opt = document.createElement("option");
      opt.value = item.id;
      opt.textContent = compareOptionLabel(item);
      select.appendChild(opt);
    });

    var has = own.length > 0;
    select.hidden = !has;
    if (goBtn) goBtn.disabled = !has;
    if (empty) empty.hidden = has;
    if (has && prev) {
      // Preserve the selection across a language-driven re-render when it still exists.
      var opts = select.options;
      for (var i = 0; i < opts.length; i++) {
        if (opts[i].value === prev) { select.value = prev; break; }
      }
    }
  }

  // Run (or re-run) the comparison. The narrative and its deep reading are cached server-side per
  // (pair, language), so a comparison the reader has already loaded comes back instantly; `refresh`
  // is the escape hatch that asks the server to drop those two keys and produce them again.
  function runCompare(refresh) {
    if (!state.chart || !state.birth) return;
    var select = $("fr-compare-select");
    var otherId = select ? select.value : "";
    if (!otherId) { setCompareStatus(t("compare.needPick"), true); return; }
    var btn = $("fr-compare-btn");
    var result = $("fr-compare-result");
    setButtonLoading(btn, true);
    setRefreshBusy("fr-refresh-compare", true);
    if (result) { result.hidden = true; result.innerHTML = ""; }
    // A refreshed comparison must not redisplay the deep reading it just asked to be redone; the
    // server has dropped it too, so the next expand fetches a genuinely new one.
    if (refresh) state.compareDetail = null;
    setCompareStatus(t(refresh ? "read.refreshing" : "compare.comparing"), false);
    aiPost("/api/compare", {
      chart: state.chart, otherId: otherId, lang: lang, refresh: !!refresh,
    }, { timeoutMs: 120000, priority: 15 }).then(function (res) {
      setButtonLoading(btn, false);
      setRefreshBusy("fr-refresh-compare", false);
      if (!res.ok || !res.data || !res.data.comparison) {
        setCompareStatus((res.data && res.data.message) || t("compare.fail"), true);
        return;
      }
      setCompareStatus("", false);
      state.lastCompareId = otherId;
      renderCompareResult(res.data);
      // Only worth offering once there is an AI reading on screen to re-roll: the deterministic
      // breakdown is pure maths and identical every time.
      if (res.data.analysis) showRefresh("fr-refresh-compare");
      else hideRefresh("fr-refresh-compare");
    }).catch(function () {
      setButtonLoading(btn, false);
      setRefreshBusy("fr-refresh-compare", false);
      setCompareStatus(t("compare.fail"), true);
    });
  }

  // Reset the on-screen comparison when the current chart changes, so a stale result (and its
  // remembered target) can't be recomputed against a different chart on a later language switch.
  function clearCompareResult() {
    state.lastCompareId = null;
    state.compareDetail = null; // drop the cached deep reading so a new pair can't show stale detail
    var host = $("fr-compare-result");
    if (host) { host.hidden = true; host.innerHTML = ""; }
    hideRefresh("fr-refresh-compare"); // nothing on screen to regenerate
    setCompareStatus("", false);
  }

  // Re-run the on-screen comparison after a language switch. The comparison's text — the
  // deterministic tương hợp / xung khắc points, the verdict and the AI reading — is produced by the
  // backend in the requested language, so it cannot be relabelled client-side; the only faithful way
  // to switch it to English (or back) is to recompute it. No-op when no comparison is displayed.
  function refreshCompareLanguage() {
    var host = $("fr-compare-result");
    if (!host || host.hidden || !state.lastCompareId) return;
    if (!state.chart || !state.birth) return;
    var select = $("fr-compare-select");
    if (select) {
      var opts = select.options;
      for (var i = 0; i < opts.length; i++) {
        if (opts[i].value === state.lastCompareId) { select.value = state.lastCompareId; break; }
      }
    }
    runCompare();
  }

  function renderCompareResult(data) {
    var host = $("fr-compare-result");
    if (!host) return;
    host.innerHTML = "";
    host.hidden = false;
    var cmp = data.comparison || {};

    var withWho = data.other
      ? (data.other.self ? t("compare.selfTag") : (data.other.owner || t("compare.anon")))
      : "";
    if (data.other) {
      var whoEl = document.createElement("p");
      whoEl.className = "fr-compare-who";
      whoEl.textContent = t("compare.withWho") +
        ((data.other.name ? data.other.name + " — " : "") + withWho);
      host.appendChild(whoEl);
    }

    // Qualitative headline — no percentage. The verdict is a plain-language band ("Khá hợp"),
    // grounded in the harmony/conflict reasons listed below it, not a false-precision score.
    var head = document.createElement("div");
    head.className = "fr-compare-verdict";
    var vLabel = document.createElement("span");
    vLabel.className = "fr-compare-verdict-label";
    vLabel.textContent = t("compare.overall");
    var vVal = document.createElement("b");
    vVal.className = "fr-compare-verdict-val";
    vVal.textContent = cmp.verdict || "";
    head.appendChild(vLabel);
    head.appendChild(vVal);
    host.appendChild(head);

    host.appendChild(compareList(t("compare.harmonies"), cmp.harmonies, "fr-compare-hop"));
    host.appendChild(compareList(t("compare.conflicts"), cmp.conflicts, "fr-compare-xung"));
    if (cmp.neutral && cmp.neutral.length) {
      host.appendChild(compareList(t("compare.neutral"), cmp.neutral, "fr-compare-trung"));
    }

    if (data.analysis) {
      var box = document.createElement("div");
      box.className = "fr-compare-analysis";
      var h = document.createElement("h4");
      h.textContent = t("compare.analysis");
      var p = document.createElement("p");
      p.textContent = data.analysis;
      box.appendChild(h);
      box.appendChild(p);
      host.appendChild(box);
      // Deeper, đại-vận-based interpretation, loaded on demand when the reader expands it.
      host.appendChild(buildCompareDetail());
    }
  }

  // The expandable "detailed interpretation" of a comparison: a toggle that fetches the long,
  // đại-vận-based deep reading from /api/compare/detail on first open, then caches it. Mirrors the
  // per-aspect card pattern so it feels the same as the rest of the reader.
  function buildCompareDetail() {
    var wrap = document.createElement("div");
    wrap.className = "fr-compare-detail";
    var head = document.createElement("div");
    head.className = "fr-aspect-head";
    var h4 = document.createElement("h4");
    h4.textContent = t("compare.detailTitle");
    var btn = document.createElement("button");
    btn.type = "button";
    btn.className = "fr-aspect-toggle";
    btn.setAttribute("aria-expanded", "false");
    btn.textContent = t("read.detailShow");
    head.appendChild(h4);
    head.appendChild(btn);
    var detail = document.createElement("div");
    detail.className = "fr-aspect-detail";
    detail.hidden = true;
    wrap.appendChild(head);
    wrap.appendChild(detail);
    btn.addEventListener("click", function () {
      var open = detail.hidden === false;
      if (open) {
        detail.hidden = true;
        btn.setAttribute("aria-expanded", "false");
        btn.textContent = t("read.detailShow");
        return;
      }
      detail.hidden = false;
      btn.setAttribute("aria-expanded", "true");
      btn.textContent = t("read.detailHide");
      if (detail.getAttribute("data-loaded") === "1") return;
      loadCompareDetail(detail);
    });
    return wrap;
  }

  function loadCompareDetail(detail) {
    if (state.compareDetail) {
      renderReadingLines(detail, state.compareDetail);
      detail.setAttribute("data-loaded", "1");
      return;
    }
    if (!state.chart || !state.lastCompareId) {
      detail.innerHTML = '<p class="fr-note"></p>';
      detail.querySelector("p").textContent = t("read.detailFail");
      return;
    }
    detail.innerHTML = "";
    var steps = makeSteps(detail);
    steps.add("compare", t("read.detailLoading"));
    steps.note(t("step.queued"));
    aiPost("/api/compare/detail", {
      chart: state.chart, otherId: state.lastCompareId, lang: lang,
    }, {
      timeoutMs: 180000,
      priority: 20,
      onStart: function () { stepRunning(steps, "compare"); steps.note(""); },
    }).then(function (res) {
      if (!res.ok || !res.data || !res.data.detail) {
        detail.innerHTML = '<p class="fr-note"></p>';
        detail.querySelector("p").textContent =
          (res.data && res.data.message) || t("read.detailFail");
        return;
      }
      stepDone(steps, "compare");
      state.compareDetail = res.data.detail;
      renderReadingLines(detail, res.data.detail);
      detail.setAttribute("data-loaded", "1");
    }).catch(function () {
      detail.innerHTML = '<p class="fr-note">' + t("read.conn") + "</p>";
    });
  }

  function compareList(title, items, cls) {
    var wrap = document.createElement("div");
    wrap.className = "fr-compare-group " + cls;
    if (!items || !items.length) { wrap.hidden = true; return wrap; }
    var h = document.createElement("h4");
    h.textContent = title;
    wrap.appendChild(h);
    var ul = document.createElement("ul");
    items.forEach(function (line) {
      var li = document.createElement("li");
      li.textContent = line;
      ul.appendChild(li);
    });
    wrap.appendChild(ul);
    return wrap;
  }

  function initCompare() {
    var login = $("fr-compare-login");
    if (login) login.addEventListener("click", function (e) {
      e.preventDefault();
      stashPendingAndSignIn();
    });
    var btn = $("fr-compare-btn");
    if (btn) btn.addEventListener("click", function () { runCompare(false); });
    // Refresh: the comparison came out poorly (or a chart was corrected) and the reader wants it
    // produced again — narrative and deep reading both, like the other reading panels.
    var again = $("fr-refresh-compare");
    if (again) again.addEventListener("click", function () { runCompare(true); });
  }

  function toggleAiControls() {
    var on = state.aiEnabled;
    ["fr-load-aspects", "fr-load-daivan"].forEach(function (id) {
      var el = $(id);
      if (el) el.style.display = on ? "" : "none";
    });
    // With the AI off there is nothing to regenerate, so the refresh controls go with them.
    if (!on) {
      hideRefresh("fr-refresh-aspects");
      hideRefresh("fr-refresh-daivan");
      hideRefresh("fr-refresh-compare");
    }
    var chat = $("fr-chat-form");
    if (chat) chat.style.display = on ? "flex" : "none";
    var intro = document.querySelector(".fr-chat-intro");
    if (intro) intro.textContent = on ? t("chat.intro") : t("chat.disabled");
  }

  // --- Reading progress (auto-saved for a signed-in user's saved chart) ---
  //
  // For a chart the reader has saved to their account ("created a profile"), we remember which
  // interpretation sections they have opened — the six-aspect summaries, each expanded aspect
  // detail, the đại vận overview and each expanded period — and persist that to the server. When
  // they re-open the saved chart later, restoreProgress() replays those opens so they pick up
  // exactly where they left off, in whatever language the UI is now in. The record is
  // language-independent: it names the sections seen, never their (already server-cached) text.

  function resetProgress() {
    state.progress = { aspectsLoaded: false, daiVanLoaded: false, aspects: [], periods: [] };
  }

  // Mutate the progress record via `fn`, then persist it (debounced). No-ops when this chart isn't a
  // saved one (nothing to attach progress to) or while we're replaying saved progress.
  function markProgress(fn) {
    if (!state.progress) resetProgress();
    if (state.restoringProgress) return;
    var before = JSON.stringify(state.progress);
    fn(state.progress);
    if (JSON.stringify(state.progress) === before) return; // nothing actually changed
    if (!state.loadedSavedId || !state.saveEnabled || !state.authed) return;
    scheduleSaveProgress();
  }

  function markAspectsLoaded() {
    markProgress(function (p) { p.aspectsLoaded = true; });
  }
  function markDaiVanLoaded() {
    markProgress(function (p) { p.daiVanLoaded = true; });
  }
  function markAspectViewed(key) {
    markProgress(function (p) {
      if (p.aspects.indexOf(key) === -1) p.aspects.push(key);
    });
  }
  function markPeriodViewed(index) {
    markProgress(function (p) {
      if (p.periods.indexOf(index) === -1) p.periods.push(index);
    });
  }

  function scheduleSaveProgress() {
    if (_progressTimer) clearTimeout(_progressTimer);
    _progressTimer = setTimeout(saveProgressNow, 700);
  }

  function saveProgressNow() {
    _progressTimer = null;
    var id = state.loadedSavedId;
    if (!id || !state.progress || !state.saveEnabled || !state.authed) return;
    var body = {
      progress: {
        aspectsLoaded: !!state.progress.aspectsLoaded,
        daiVanLoaded: !!state.progress.daiVanLoaded,
        aspects: state.progress.aspects.slice(),
        periods: state.progress.periods.slice(),
        lang: lang,
      },
      lang: lang,
    };
    // Best-effort: a failed progress save must never disturb the reading, so errors are swallowed.
    reqJSON("PUT", "/api/saved/" + encodeURIComponent(id) + "/progress", body).catch(function () {});
  }

  // Replay a saved chart's stored progress: re-open the summaries/overview the reader had loaded and
  // re-expand the aspect and period details they had viewed, so they resume where they left off.
  function restoreProgress(progress) {
    resetProgress();
    if (!progress) return;
    var aspects = Array.isArray(progress.aspects) ? progress.aspects : [];
    var periods = Array.isArray(progress.periods) ? progress.periods : [];
    if (!progress.aspectsLoaded && !progress.daiVanLoaded) return;
    state.restoringProgress = true;
    var pending = 0;
    var settle = function () {
      pending -= 1;
      if (pending <= 0) {
        state.restoringProgress = false;
        // Adopt the restored record as the live one so further viewing keeps extending it.
        state.progress = {
          aspectsLoaded: !!progress.aspectsLoaded,
          daiVanLoaded: !!progress.daiVanLoaded,
          aspects: aspects.slice(),
          periods: periods.slice(),
        };
      }
    };
    if (progress.aspectsLoaded) {
      pending += 1;
      runLoadAspects(function () {
        aspects.forEach(function (key) { expandAspect(key); });
        settle();
      });
    }
    if (progress.daiVanLoaded) {
      pending += 1;
      runLoadDaiVan(function () {
        periods.forEach(function (index) { expandPeriod(index); });
        settle();
      });
    }
    if (pending === 0) state.restoringProgress = false;
  }

  // Programmatically expand a rendered aspect card / đại vận period, as if the reader had clicked it.
  function expandAspect(key) {
    var card = document.querySelector('#fr-aspects .fr-aspect[data-aspect="' + key + '"]');
    if (!card) return;
    var btn = card.querySelector(".fr-aspect-toggle");
    var detail = card.querySelector(".fr-aspect-detail");
    if (btn && detail && detail.hidden) btn.click();
  }
  function expandPeriod(index) {
    var wrap = document.querySelector('#fr-daivan .fr-dv-period[data-period="' + index + '"]');
    if (!wrap) return;
    var btn = wrap.querySelector(".fr-dv-toggle");
    var body = wrap.querySelector(".fr-dv-body");
    if (btn && body && body.hidden) btn.click();
  }

  // --- The loading steps list --------------------------------------------------
  //
  // A reading is not one wait, it is several: eleven summaries arrive in four groups, the đại vận
  // section in five parts, and each of those is a separate call that can sit queued behind another.
  // A single spinner collapses all of that into "something is happening", which is exactly what the
  // app owner objected to — you cannot tell a section that is nearly done from one that has not
  // started, and a 90s wait with no visible movement reads as a hang.
  //
  // So every multi-call panel now shows its steps by name, in the order they run, and each step
  // says which of four states it is in: waiting its turn, being written, done, or failed. The names
  // are the actual contents being generated ("Luận đại vận 3, 4", "Kể lại bằng hình ảnh"), never a
  // generic phase, so the list doubles as a table of contents for what is about to appear.
  //
  // Nothing here invents progress: a step only moves because the request it stands for moved. That
  // is why `aiPost` gained `onStart` — "đang chờ tới lượt" is a real state of the client queue, and
  // showing a spinner during it would be a lie the reader can catch by timing it.
  function makeSteps(target) {
    var box = document.createElement("div");
    box.className = "fr-steps";
    box.setAttribute("role", "status");
    box.setAttribute("aria-live", "polite");
    var list = document.createElement("ol");
    list.className = "fr-steps-list";
    box.appendChild(list);
    var note = document.createElement("p");
    note.className = "fr-steps-note";
    note.hidden = true;
    box.appendChild(note);
    // Pinned to the top of the panel, directly under its heading — never appended as a footer.
    // A panel fills in from several calls, so a box that merely sat after whatever existed when it
    // was created slid further down the page with every part that landed: the reader had to chase
    // "what is happening" downwards while reading the section from the top. It now stays put and
    // everything the panel produces is written *below* it — which is why anything that wants to
    // land at the head of a panel anchors on `contentTop(target)`, never on `target.firstChild`.
    target.insertBefore(box, target.firstChild);

    var api = {
      el: box,
      // Declare a step up front, so the reader can see what is coming as well as what is done.
      add: function (id, label) {
        var li = document.createElement("li");
        li.className = "fr-steps-item is-waiting";
        li.setAttribute("data-step", id);
        var icon = document.createElement("span");
        icon.className = "fr-steps-icon";
        icon.setAttribute("aria-hidden", "true");
        var text = document.createElement("span");
        text.className = "fr-steps-label";
        text.textContent = label;
        li.appendChild(icon);
        li.appendChild(text);
        list.appendChild(li);
        return li;
      },
      find: function (id) {
        return list.querySelector('.fr-steps-item[data-step="' + cssEscape(id) + '"]');
      },
      set: function (id, state, label) {
        var li = api.find(id);
        if (!li) return null;
        li.className = "fr-steps-item is-" + state;
        if (label) li.querySelector(".fr-steps-label").textContent = label;
        return li;
      },
      // A one-line count under the steps: how much of the panel is already readable.
      note: function (text) {
        note.textContent = text || "";
        note.hidden = !text;
      },
      // Done steps stay on screen while the panel is still working — the list is the record of what
      // has been produced — but the whole box goes when there is nothing left to wait for.
      remove: function () {
        if (box.parentNode) box.parentNode.removeChild(box);
      },
    };
    return api;
  }

  // Attribute-selector-safe ids. Ours are ASCII ("periods:0", an aspect key), so the escape only
  // has to survive the colon, but doing it properly costs one line and cannot be got wrong later.
  function cssEscape(value) {
    var s = String(value);
    if (window.CSS && CSS.escape) return CSS.escape(s);
    return s.replace(/[^a-zA-Z0-9_-]/g, function (c) { return "\\" + c; });
  }

  // The four state transitions every caller uses, so a panel never hand-rolls a class name.
  function stepWaiting(steps, id) { if (steps) steps.set(id, "waiting"); }
  function stepRunning(steps, id) { if (steps) steps.set(id, "running"); }
  function stepDone(steps, id) { if (steps) steps.set(id, "done"); }
  function stepFailed(steps, id) { if (steps) steps.set(id, "failed"); }

  // Load the aspect summaries — progressively. `cb` runs once every group has settled (or failed,
  // so a restore never hangs). With `refresh` the server is told to forget what it cached for this
  // chart and ask the model again — see initReadings().
  //
  // Eleven summaries used to arrive as one response, which meant one 20-40s stare at a spinner and
  // one all-or-nothing failure. They now arrive in groups of two or three: each is rendered the
  // moment it lands, a footer says how many sections are in and that more are still coming, and a
  // group that fails offers its own retry instead of wiping the panel. The groups themselves are
  // scheduled (AI_CONCURRENCY at a time) so the panel never fires eleven aspects' worth of work at
  // the model in one breath.
  function runLoadAspects(cb, refresh) {
    var btn = $("fr-load-aspects");
    setButtonLoading(btn, true);
    setRefreshBusy("fr-refresh-aspects", true);
    var target = $("fr-aspects");
    target.innerHTML = "";
    // Which run this is. A "Thử lại phần này" button stays clickable after the panel settles, and
    // "Làm mới" is enabled at the same moment — so a retry can still be in flight when the panel is
    // reloaded, and its response would otherwise be rendered into the *new* panel as a duplicate
    // card holding pre-refresh text. Every handler below checks it is still the current run.
    state.aspectsRun = (state.aspectsRun || 0) + 1;
    var runId = state.aspectsRun;
    var current = function () { return state.aspectsRun === runId; };
    // A refreshed panel must not redisplay the deep readings it just asked to be redone; the server
    // has dropped them too, so the next expand fetches a genuinely new one.
    if (refresh) state.aspectDetails = {};

    var groups = aspectGroups();
    var total = 0;
    groups.forEach(function (g) { total += g.length; });

    var hint = document.createElement("p");
    hint.className = "fr-note fr-aspects-hint";
    hint.textContent = t("read.summaryHint");
    target.appendChild(hint);

    var progress = makeSteps(target);
    groups.forEach(function (g, i) {
      progress.add("g" + i, t("step.aspects").replace("{names}", groupLabel(g)));
    });

    var done = 0, loaded = 0, failed = 0, settled = false;
    var setProgress = function () {
      progress.note(t(refresh ? "read.refreshingPart" : "read.loadingPart")
        .replace("{done}", loaded).replace("{total}", total));
    };
    setProgress();

    var finish = function () {
      if (settled) return;
      settled = true;
      progress.remove();
      setRefreshBusy("fr-refresh-aspects", false);
      setButtonLoading(btn, false);
      if (!loaded) {
        // Every group that failed already shows its own message and its own retry, so the panel
        // only speaks for itself when nothing failed and nothing came back either.
        if (!failed) {
          var note = document.createElement("p");
          note.className = "fr-note";
          note.textContent = t("read.empty");
          target.appendChild(note);
        }
        if (cb) cb(false);
        return;
      }
      markAspectsLoaded();
      showRefresh("fr-refresh-aspects");
      appendBasis(target);
      refreshPickers();
      if (cb) cb(true);
    };

    // `retry` is a re-run of one group after the panel has already settled: it renders into the
    // same slot but must not re-run the whole-panel bookkeeping (which would double-count, or
    // report a failure the reader has just fixed).
    var loadGroup = function (index, retry) {
      var slot = groupSlot(target, index);
      slot.innerHTML = "";
      if (retry) {
        var wait = document.createElement("p");
        wait.className = "fr-spinner";
        wait.textContent = t("read.loading");
        slot.appendChild(wait);
      }
      return aiPost("/api/interpret/group",
        { chart: state.chart, lang: lang, group: index, refresh: !!refresh },
        {
          timeoutMs: 90000,
          priority: retry ? 20 : (index === 0 ? 12 : 10 - index),
          onStart: function () { if (current()) stepRunning(progress, "g" + index); },
        }
      ).then(function (res) {
        if (!current()) return;
        if (!res.ok) {
          // The route is missing (an older server): fall back to the one-shot panel rather than
          // showing eleven empty cards. Signalled by rejecting with a sentinel the caller catches.
          // Only the initial run may do that — a retry has no Promise.all above it to catch the
          // sentinel, so for a retry a 404 is simply this part failing again.
          if ((res.status === 404 || res.status === 405) && !retry) throw { frFallback: true };
          stepFailed(progress, "g" + index);
          groupFailed(slot, index, (res.data && res.data.message) || t("read.fail"), loadGroup);
          if (!retry) failed++;
          return;
        }
        slot.remove();
        stepDone(progress, "g" + index);
        var got = res.data && res.data.aspects ? res.data.aspects : {};
        Object.keys(got).forEach(function (key) {
          if (!got[key]) return;
          if (insertAspectCard(target, key, got[key])) loaded++;
        });
        if (retry) {
          failed = Math.max(0, failed - 1);
          markAspectsLoaded();
          showRefresh("fr-refresh-aspects");
        } else {
          setProgress();
        }
        refreshPickers();
      }, function (err) {
        if (err && err.frFallback) throw err;
        if (!current()) return;
        stepFailed(progress, "g" + index);
        groupFailed(slot, index, t("read.conn"), loadGroup);
        if (!retry) failed++;
      }).then(function () {
        if (retry) return;
        done++;
        if (done >= groups.length) finish();
      }, function (err) {
        // Only the fallback sentinel may escape: anything else reaching here (an unexpected throw
        // in a handler above, or a retry that 404s) would otherwise skip `done++` and leave the
        // panel wedged — buttons disabled for the session, and `restoringProgress` stuck true,
        // which silently stops every progress save.
        if (err && err.frFallback) throw err;
        if (retry) return;
        done++;
        if (done >= groups.length) finish();
      });
    };

    var runAll = function () {
      var chain = [];
      for (var i = 0; i < groups.length; i++) chain.push(loadGroup(i));
      return Promise.all(chain);
    };

    runAll().catch(function (err) {
      if (!current()) return;
      if (!(err && err.frFallback)) { finish(); return; }
      settled = true;
      // One shot, the old way, with a timeout that actually covers the call it is waiting for.
      progress.remove();
      target.innerHTML = '<p class="fr-spinner">' + t(refresh ? "read.refreshing" : "read.loading") + "</p>";
      aiPost("/api/interpret", { chart: state.chart, lang: lang, refresh: !!refresh },
        { timeoutMs: 120000, priority: 12 }).then(function (res) {
        if (!current()) return;
        setRefreshBusy("fr-refresh-aspects", false);
        setButtonLoading(btn, false);
        if (!res.ok) {
          target.innerHTML = '<p class="fr-note"></p>';
          target.querySelector("p").textContent = (res.data && res.data.message) || t("read.fail");
          if (cb) cb(false);
          return;
        }
        renderAspects(res.data.aspects);
        markAspectsLoaded();
        showRefresh("fr-refresh-aspects");
        if (cb) cb(true);
      }).catch(function () {
        if (!current()) return;
        setRefreshBusy("fr-refresh-aspects", false);
        setButtonLoading(btn, false);
        target.innerHTML = '<p class="fr-note">' + t("read.conn") + "</p>";
        if (cb) cb(false);
      });
    });
  }

  // The canonical render order. A group can arrive before an earlier one does, so every card is
  // placed at its own position rather than appended where it landed.
  var ASPECT_ORDER = ["tong_quan", "cong_viec", "tai_bach", "suc_khoe", "hon_nhan", "ban_be",
    "gia_dinh", "phuc_duc", "dien_trach", "tu_tuc", "huynh_de"];

  // The server's grouping (from /config) — the fallback keeps the panel working if /config was
  // never reached, and matches llm.SUMMARY_GROUPS.
  var DEFAULT_ASPECT_GROUPS = [
    ["tong_quan", "cong_viec", "tai_bach"],
    ["suc_khoe", "hon_nhan", "gia_dinh"],
    ["ban_be", "phuc_duc", "dien_trach"],
    ["tu_tuc", "huynh_de"],
  ];

  function aspectGroups() {
    var g = state.aspectGroups;
    return (g && g.length) ? g : DEFAULT_ASPECT_GROUPS;
  }

  function insertAspectCard(target, key, text) {
    var order = ASPECT_ORDER.indexOf(key);
    if (order === -1) order = ASPECT_ORDER.length;
    // One card per aspect, always: a late response must replace its card, never sit beside it.
    var previous = target.querySelector('.fr-aspect[data-aspect="' + key + '"]');
    if (previous) previous.remove();
    var card = buildAspectCard(key, text);
    card.setAttribute("data-order", order);
    var existing = target.querySelectorAll(".fr-aspect");
    var anchor = null;
    for (var i = 0; i < existing.length; i++) {
      if (parseInt(existing[i].getAttribute("data-order"), 10) > order) { anchor = existing[i]; break; }
    }
    target.insertBefore(card, anchor);
    return !previous; // false when this replaced a card, so a count of cards stays exact
  }

  // Where a panel's content starts: immediately *under* the pinned steps box, or at the very top
  // once the box has gone. Anything that wants to land at the head of a panel must go through this
  // — `target.firstChild` would put it above the status line and push the status down, which is the
  // exact behaviour the box is pinned to avoid. Content that simply follows what is already there
  // needs nothing at all: appending now lands below the box, because the box is above it.
  function contentTop(target) {
    var kids = target.children;
    for (var i = 0; i < kids.length; i++) {
      if (kids[i].classList && kids[i].classList.contains("fr-steps")) return kids[i].nextSibling;
    }
    return target.firstChild;
  }

  // A per-group placeholder, so a failure (or a retry) is scoped to the two or three cards it
  // covers instead of the whole panel.
  function groupSlot(target, index) {
    var slot = target.querySelector('.fr-group-slot[data-group="' + index + '"]');
    if (slot) return slot;
    slot = document.createElement("div");
    slot.className = "fr-group-slot";
    slot.setAttribute("data-group", index);
    target.appendChild(slot);
    return slot;
  }

  function groupFailed(slot, index, message, retry) {
    slot.innerHTML = "";
    var note = document.createElement("p");
    note.className = "fr-note fr-group-fail";
    note.textContent = message;
    var again = document.createElement("button");
    again.type = "button";
    again.className = "fr-btn fr-btn-ghost fr-btn-sm";
    again.textContent = t("read.retryPart");
    again.addEventListener("click", function () {
      again.disabled = true;
      retry(index, true);
    });
    note.appendChild(document.createTextNode(" "));
    note.appendChild(again);
    slot.appendChild(note);
  }

  // Load the đại vận panel (shared by the click handler and progress-restore) — in steps, so the
  // reader gets something to read straight away and can see what is still coming.
  //
  // The period list is pure chart maths and comes back in milliseconds; the overview above it used
  // to be ONE 60-150s reading covering every decade and then retelling all of them as a picture, so
  // nothing appeared until all of it had been written — "chờ load hết từ đại vận 1 đến 7 thì mới
  // hiện ra một thể", in the app owner's words. It is now generated in parts (see
  // llm.dai_van_overview_parts): a couple of decades each, then the closing picture. Each part is
  // rendered the moment it lands, the steps list names the part being written, and a part that
  // fails costs only its own paragraphs and offers its own retry.
  function runLoadDaiVan(cb, refresh) {
    var btn = $("fr-load-daivan");
    setButtonLoading(btn, true);
    setRefreshBusy("fr-refresh-daivan", true);
    var target = $("fr-daivan");
    target.innerHTML = "";
    // Same guard as the aspects panel: a reload while a part is still in flight must not have the
    // old response rendered into the new panel (see runLoadAspects).
    state.daiVanRun = (state.daiVanRun || 0) + 1;
    var runId = state.daiVanRun;
    var current = function () { return state.daiVanRun === runId; };

    var steps = makeSteps(target);
    steps.add("periods", t("step.daivanPeriods"));
    stepRunning(steps, "periods");

    var settled = false;
    var finish = function (ok) {
      if (settled) return;
      settled = true;
      steps.remove();
      setRefreshBusy("fr-refresh-daivan", false);
      setButtonLoading(btn, false);
      if (cb) cb(ok);
    };
    var panelFailed = function (message) {
      if (!current() || settled) return;
      var note = document.createElement("p");
      note.className = "fr-note fr-group-fail";
      note.textContent = message;
      target.insertBefore(note, contentTop(target));
      // The periods may already be on screen and readable, so this is only a whole-panel failure
      // when nothing was drawn at all.
      var drawn = target.querySelector(".fr-dv-period");
      if (drawn) { markDaiVanLoaded(); showRefresh("fr-refresh-daivan"); }
      finish(!!drawn);
    };

    // Step 1 — the periods. Deterministic, so it is not scheduled behind the AI queue.
    postJSON("/api/dai-van/periods", { chart: state.chart, lang: lang }, { timeoutMs: 20000 })
      .then(function (res) {
        if (!current()) return null;
        var periods = (res.ok && res.data && res.data.periods) || [];
        if (periods.length) {
          renderDaiVanPeriods(target, periods);
          refreshPickers();
          stepDone(steps, "periods");
        } else {
          stepFailed(steps, "periods");
        }
        // The plan comes back with the periods, so the whole list of steps can be shown before the
        // first one has even started — the reader sees what the section will contain, not just that
        // it is busy.
        return (res.ok && res.data && res.data.parts) || null;
      }, function () { return null; })
      .then(function (parts) {
        if (!current()) return;
        if (parts && parts.length) return loadDaiVanParts(parts, steps, target, current, refresh, finish, panelFailed);
        return loadDaiVanWhole(steps, target, current, refresh, finish, panelFailed);
      })
      .catch(function () { panelFailed(t("read.conn")); });
  }

  // The overview, part by part. Technical parts run concurrently (the AI queue caps how many are
  // actually in flight); the closing picture is deliberately last and sequential, because the
  // server hands it the technical paragraphs to retell and they have to exist first.
  function loadDaiVanParts(parts, steps, target, current, refresh, finish, panelFailed) {
    parts.forEach(function (part, index) {
      steps.add("part:" + part.id, daiVanPartLabel(part));
      part.order = index;
    });

    var box = daiVanSummaryBox(target);
    var loaded = 0, failed = 0;

    var loadPart = function (part, retry) {
      var slotId = "part:" + part.id;
      var slot = daiVanPartSlot(box, part);
      slot.innerHTML = "";
      if (retry) {
        var wait = document.createElement("p");
        wait.className = "fr-spinner";
        wait.textContent = t("read.loading");
        slot.appendChild(wait);
      }
      return aiPost("/api/dai-van/part",
        { chart: state.chart, lang: lang, part: part.id, refresh: !!refresh },
        {
          timeoutMs: 150000,
          priority: retry ? 20 : 11 - part.order,
          onStart: function () { if (current()) stepRunning(steps, slotId); },
        }
      ).then(function (res) {
        if (!current()) return;
        if (!res.ok) {
          // An older server without the part route: fall back to the one-shot overview rather
          // than leaving the section empty. Only the initial run may do that.
          if ((res.status === 404 || res.status === 405) && !retry) throw { frFallback: true };
          stepFailed(steps, slotId);
          daiVanPartFailed(slot, part, (res.data && res.data.message) || t("read.fail"), loadPart);
          if (!retry) failed++;
          return;
        }
        stepDone(steps, slotId);
        fillReadingBlock(slot, res.data.text || "");
        if (retry) failed = Math.max(0, failed - 1);
        loaded++;
        markDaiVanLoaded();
        showRefresh("fr-refresh-daivan");
        refreshPickers();
      }, function (err) {
        if (err && err.frFallback) throw err;
        if (!current()) return;
        stepFailed(steps, slotId);
        daiVanPartFailed(slot, part, t("read.conn"), loadPart);
        if (!retry) failed++;
      });
    };

    var technical = parts.filter(function (p) { return p.kind !== "story"; });
    var story = parts.filter(function (p) { return p.kind === "story"; });
    return Promise.all(technical.map(function (p) { return loadPart(p); }))
      .then(function () {
        if (!current()) return null;
        // Nothing to retell: skip the picture rather than asking for one built on nothing.
        if (!loaded || !story.length) {
          story.forEach(function (p) { steps.set("part:" + p.id, "skipped"); });
          return null;
        }
        return Promise.all(story.map(function (p) { return loadPart(p); }));
      })
      .then(function () {
        if (!current()) return;
        if (!loaded) { panelFailed(t("read.fail")); return; }
        markDaiVanLoaded();
        showRefresh("fr-refresh-daivan");
        refreshPickers();
        finish(true);
      })
      .catch(function (err) {
        if (!current()) return;
        if (!(err && err.frFallback)) { panelFailed(t("read.conn")); return; }
        box.remove();
        return loadDaiVanWhole(steps, target, current, refresh, finish, panelFailed);
      });
  }

  // The pre-parts path: one call for the whole overview. Kept for a server that does not serve
  // parts, and reached only through the fallback above.
  function loadDaiVanWhole(steps, target, current, refresh, finish, panelFailed) {
    steps.add("whole", t("read.loadingDaiVan"));
    return aiPost("/api/dai-van", { chart: state.chart, lang: lang, refresh: !!refresh },
      {
        timeoutMs: 180000,
        priority: 11,
        onStart: function () { if (current()) stepRunning(steps, "whole"); },
      })
      .then(function (res) {
        if (!current()) return;
        if (!res.ok) {
          stepFailed(steps, "whole");
          panelFailed((res.data && res.data.message) || t("read.fail"));
          return;
        }
        stepDone(steps, "whole");
        if (!target.querySelector(".fr-dv-period")) {
          renderDaiVanPeriods(target, res.data.periods);
        }
        renderDaiVanSummary(target, res.data.summary);
        markDaiVanLoaded();
        showRefresh("fr-refresh-daivan");
        refreshPickers();
        finish(true);
      })
      .catch(function () {
        if (!current()) return;
        stepFailed(steps, "whole");
        panelFailed(t("read.conn"));
      });
  }

  // The step title of one overview part — the decades it covers, or the closing picture.
  function daiVanPartLabel(part) {
    if (part.kind === "story") return t("step.daivanStory");
    return t("step.daivanPeriod").replace("{names}", (part.periods || []).join(", "));
  }

  function daiVanPartFailed(slot, part, message, retry) {
    slot.innerHTML = "";
    var note = document.createElement("p");
    note.className = "fr-note fr-group-fail";
    note.textContent = message;
    var again = document.createElement("button");
    again.type = "button";
    again.className = "fr-btn fr-btn-ghost fr-btn-sm";
    again.textContent = t("read.retryPart");
    again.addEventListener("click", function () {
      again.disabled = true;
      retry(part, true);
    });
    note.appendChild(document.createTextNode(" "));
    note.appendChild(again);
    slot.appendChild(note);
  }

  // The refresh control only makes sense once there is a reading on screen to redo, so it appears
  // with the first successful load and hides again whenever the panel is emptied (a new chart).
  function showRefresh(id) {
    var el = $(id);
    if (el && state.aiEnabled) el.hidden = false;
  }

  function hideRefresh(id) {
    var el = $(id);
    if (el) el.hidden = true;
  }

  function setRefreshBusy(id, busy) {
    var el = $(id);
    setButtonLoading(el, busy);
  }

  function initReadings() {
    $("fr-load-aspects").addEventListener("click", function () {
      runLoadAspects();
    });

    $("fr-load-daivan").addEventListener("click", function () {
      runLoadDaiVan();
    });

    // Refresh: the chart was corrected, or the reading simply came out poorly, and the reader wants
    // it produced again. Both panels reload themselves whole — summaries *and* the deep readings
    // behind them — because the cached detail of a stale summary is just as stale.
    $("fr-refresh-aspects").addEventListener("click", function () {
      runLoadAspects(null, true);
    });

    $("fr-refresh-daivan").addEventListener("click", function () {
      runLoadDaiVan(null, true);
    });

    var form = $("fr-chat-form");
    form.addEventListener("submit", function (e) {
      e.preventDefault();
      sendChat();
    });
    var cv = $("fr-chat-voice");
    var cvStatus = $("fr-chat-voice-status");
    // The Azure server-token flag arrives asynchronously from /config, so decide the path at click
    // time: Azure recording (config.voice) is the improved path; the browser's own one-shot
    // recogniser is the progressive fallback. Visibility is finalised in loadConfig once we know
    // whether either path exists.
    cv.addEventListener("click", function () {
      if (state.voiceAzure) {
        toggleChatVoice(cv, cvStatus, $("fr-chat-input"));
      } else if (SR) {
        startVoice(cv, cvStatus, function (text) { $("fr-chat-input").value = text; });
      }
    });
    if (!SR) cv.hidden = true; // no browser recogniser; loadConfig re-shows it if Azure is available
  }

  var ASPECT_LABELS = {
    vi: {
      tong_quan: "Tính cách tổng quan",
      cong_viec: "Công việc & sự nghiệp",
      tai_bach: "Tài chính & tiền bạc",
      suc_khoe: "Sức khỏe",
      hon_nhan: "Hôn nhân & tình duyên",
      ban_be: "Bạn bè & giao tiếp",
      gia_dinh: "Gia đình",
      phuc_duc: "Phúc đức & nội tâm",
      dien_trach: "Nhà cửa & điền trạch",
      tu_tuc: "Con cái",
      huynh_de: "Anh chị em",
    },
    en: {
      tong_quan: "Overall character",
      cong_viec: "Work & career",
      tai_bach: "Money & finances",
      suc_khoe: "Health",
      hon_nhan: "Marriage & romance",
      ban_be: "Friends & social life",
      gia_dinh: "Family",
      phuc_duc: "Inner life & fortune",
      dien_trach: "Home & property",
      tu_tuc: "Children",
      huynh_de: "Siblings",
    },
  };

  function aspectLabel(key) {
    var table = ASPECT_LABELS[lang] || ASPECT_LABELS.vi;
    return table[key] || ASPECT_LABELS.vi[key] || key;
  }

  // The step title for one summary group: the aspects it is about, in the order they will appear.
  // Naming the contents rather than the group number is the point — "Luận tổng quan · công việc ·
  // tài chính" tells the reader what is being written and therefore what is about to show up.
  function groupLabel(keys) {
    return (keys || []).map(function (k) {
      var label = aspectLabel(k);
      return label ? label.charAt(0).toLowerCase() + label.slice(1) : k;
    }).join(" · ");
  }

  function renderAspects(aspects) {
    var target = $("fr-aspects");
    target.innerHTML = "";
    var order = ["tong_quan", "cong_viec", "tai_bach", "suc_khoe", "hon_nhan", "ban_be", "gia_dinh",
      "phuc_duc", "dien_trach", "tu_tuc", "huynh_de"];
    var any = false;
    var hint = document.createElement("p");
    hint.className = "fr-note fr-aspects-hint";
    hint.textContent = t("read.summaryHint");
    target.appendChild(hint);
    order.forEach(function (key) {
      var text = aspects[key];
      if (!text) return;
      any = true;
      target.appendChild(buildAspectCard(key, text));
    });
    if (!any) target.innerHTML = '<p class="fr-note">' + t("read.empty") + "</p>";
    appendBasis(target);
    refreshPickers();
  }

  // The reading's own footnotes, and the answer to "where does this come from?".
  //
  // The narrative deliberately carries no rule ids, source ids or versions — a reader who is not
  // auditing finds them noise, and the engine strips them from prose on the way out. That trail
  // still has to exist somewhere, so it lives here: server-computed from the same synthesis records
  // the reading was rendered from, collapsed by default, one click away. Lazily fetched, because a
  // reader who never opens it should not pay for it.
  function appendBasis(target) {
    if (!state.chart) return;
    // Both reading paths (progressive groups and a whole-panel render) end here, and a retried
    // group can settle after one of them — so never stack a second copy.
    if (target.querySelector(".fr-basis")) return;
    var box = document.createElement("details");
    box.className = "fr-basis";
    var head = document.createElement("summary");
    head.textContent = t("basis.title");
    var body = document.createElement("div");
    body.className = "fr-basis-body";
    body.innerHTML = '<p class="fr-note">' + t("basis.loading") + "</p>";
    box.appendChild(head);
    box.appendChild(body);
    target.appendChild(box);
    box.addEventListener("toggle", function () {
      if (!box.open || box.getAttribute("data-loaded") === "1") return;
      box.setAttribute("data-loaded", "1");
      postJSON("/api/synthesis", { chart: state.chart, basis: 1, lang: lang })
        .then(function (res) {
          if (!res.ok || !res.data || !res.data.rules) {
            body.innerHTML = '<p class="fr-note">' + t("basis.fail") + "</p>";
            return;
          }
          renderBasis(body, res.data);
        })
        .catch(function () {
          body.innerHTML = '<p class="fr-note">' + t("basis.fail") + "</p>";
        });
    });
  }

  function renderBasis(body, data) {
    var esc = function (s) {
      return String(s == null ? "" : s)
        .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
    };
    var html = '<p class="fr-note">' + esc(data.noteVi || "") + "</p>";
    html += "<h4>" + t("basis.rules") + "</h4><ul class=\"fr-basis-rules\">";
    (data.rules || []).forEach(function (r) {
      html += "<li><b>" + esc(r.titleVi) + "</b> <code>" + esc(r.ruleId) + " v" +
        esc(r.ruleVersion) + "</code><br>";
      html += "<span>" + t("basis.appliedTo") + ": " + esc((r.appliedTo || []).join("; ")) + "</span><br>";
      if ((r.allowedConclusions || []).length) {
        html += "<span>" + t("basis.allowed") + ": " + esc(r.allowedConclusions.join("; ")) + "</span><br>";
      }
      if ((r.exceptions || []).length) {
        html += "<span>" + t("basis.exceptions") + ": " + esc(r.exceptions.join("; ")) + "</span><br>";
      }
      if (r.schoolChoice) {
        html += "<span>" + t("basis.school") + ": " + esc(r.schoolChoice) + "</span><br>";
      }
      html += "<span class=\"fr-el-note\">" + esc(r.sourceId) + " · " + esc(r.authorityType) +
        " · " + esc(r.combinationStatus) + "</span></li>";
    });
    html += "</ul>";
    html += "<h4>" + t("basis.ruleset") + "</h4><p><code>" + esc(data.rulesetId) + " v" +
      esc(data.rulesetVersion) + "</code></p>";
    html += "<p class=\"fr-el-note\">" + t("basis.pipeline") + ": " +
      esc((data.pipeline || []).join(" → ")) + "</p>";
    html += "<h4>" + t("basis.sources") + "</h4><ul class=\"fr-basis-sources\">";
    (data.modules || []).forEach(function (m) {
      html += "<li>" + esc(m.name) + " — <code>" + esc(m.id) + "</code> (" + esc(m.status) + ")</li>";
    });
    html += "</ul>";
    if (data.noRuleCount) {
      html += "<p class=\"fr-el-note\">" + t("basis.open") + ": " + esc(data.noRuleCount) + "</p>";
    }
    body.innerHTML = html;
  }

  // One expandable aspect card: the summary is always shown; a toggle reveals the deep reading,
  // which is fetched on first expand from /api/aspect-detail and then cached for the session.
  function buildAspectCard(key, summary) {
    var el = document.createElement("div");
    el.className = "fr-aspect";
    el.setAttribute("data-aspect", key);
    var head = document.createElement("div");
    head.className = "fr-aspect-head";
    var h4 = document.createElement("h4");
    h4.textContent = aspectLabel(key);
    var btn = document.createElement("button");
    btn.type = "button";
    btn.className = "fr-aspect-toggle";
    btn.setAttribute("aria-expanded", "false");
    btn.textContent = t("read.detailShow");
    head.appendChild(h4);
    head.appendChild(btn);
    var sum = document.createElement("p");
    sum.className = "fr-aspect-summary";
    sum.textContent = summary;
    var detail = document.createElement("div");
    detail.className = "fr-aspect-detail";
    detail.hidden = true;
    el.appendChild(head);
    el.appendChild(sum);
    el.appendChild(detail);
    btn.addEventListener("click", function () {
      var open = detail.hidden === false;
      if (open) {
        detail.hidden = true;
        btn.setAttribute("aria-expanded", "false");
        btn.textContent = t("read.detailShow");
        return;
      }
      detail.hidden = false;
      btn.setAttribute("aria-expanded", "true");
      btn.textContent = t("read.detailHide");
      markAspectViewed(key);
      if (detail.getAttribute("data-loaded") === "1") return;
      loadAspectDetail(key, detail, btn);
    });
    return el;
  }

  function loadAspectDetail(key, detail, btn) {
    if (state.aspectDetails[key]) {
      renderReadingLines(detail, state.aspectDetails[key]);
      detail.setAttribute("data-loaded", "1");
      return;
    }
    setButtonLoading(btn, true);
    detail.innerHTML = "";
    var steps = makeSteps(detail);
    steps.add("detail", t("step.detail").replace("{name}", aspectLabel(key)));
    steps.note(t("step.queued"));
    // Scheduled, and at the priority of something the reader is watching open — unless we are
    // replaying saved progress, where a dozen of these are queued at once and none is being
    // watched, so they must not push the panel the reader actually asked for down the queue.
    aiPost("/api/aspect-detail", { chart: state.chart, aspect: key, lang: lang },
      {
        timeoutMs: 180000,
        priority: state.restoringProgress ? 4 : 20,
        onStart: function () { stepRunning(steps, "detail"); steps.note(""); },
      }).then(function (res) {
      setButtonLoading(btn, false);
      if (!res.ok || !res.data || !res.data.detail) {
        detail.innerHTML = '<p class="fr-note"></p>';
        detail.querySelector("p").textContent =
          (res.data && res.data.message) || t("read.detailFail");
        return;
      }
      stepDone(steps, "detail");
      state.aspectDetails[key] = res.data.detail;
      renderReadingLines(detail, res.data.detail);
      detail.setAttribute("data-loaded", "1");
    }).catch(function () {
      setButtonLoading(btn, false);
      detail.innerHTML = '<p class="fr-note">' + t("read.conn") + "</p>";
    });
  }

  // Split an AI reading into structured lines: a leading marker (an age range, a civil year +
  // can-chi, or a "Lưu ý:" / "Notes:" label) is bolded, the rest is body text. Used by both the
  // per-decade detail and any list-style reading.
  //
  // An aspect reading ends with a plain-language conclusion — a "Nói gọn:" / "In plain words:"
  // label followed by short one-line takeaways written without a single term of the subject. That
  // block is the part a reader who does not read Tử Vi is meant to be able to jump straight to, so
  // it is lifted out of the prose into a panel of its own rather than rendered as three more
  // paragraphs carrying the same visual weight as the technical argument above them.
  var PLAIN_LABEL = /^\s*[-–—•*]?\s*(Nói gọn|In plain words)\s*[:：]\s*(.*)$/i;
  var PLAIN_BULLET = /^\s*[-–—•*]\s*/;

  // The đại vận sections close with a second layer: the same argument retold as one sustained
  // picture, in words carrying no terminology at all. Like the "Nói gọn" block it is lifted into a
  // panel of its own — a reader who bounced off the technical pass is meant to be able to drop
  // straight to it — but it is prose, not takeaways, so it keeps its own shape: the lines that title
  // a stretch ("39-48 tuổi — Mười năm dao") or open the closing summary are set as headings and the
  // rest read as short paragraphs.
  var STORY_LABEL = /^\s*[-–—•*]?\s*(Nói bằng hình ảnh|In plain images)\s*[:：]\s*(.*)$/i;

  // The đại vận overview writes one paragraph per period, each opening with its own label
  // ("Đại vận 3 · 23–32 tuổi (2009–2018):"). Eight decades run together as one block is unreadable
  // on a phone, so the label is set apart and the paragraph can be found at a glance.
  var PERIOD_LEAD = /^\s*((?:Đại vận|Major period|Period)\s*\d{1,2}\b[^:：]{0,80})[:：]\s*(.*)$/i;

  function isStoryHead(text) {
    if (/^[^:：]{1,60}[:：]$/.test(text)) return true;
    return /^\s*\d{1,3}\s*(?:[-–—]|đến|to)\s*\d{1,3}\b.*[—–-]\s*\S/i.test(text);
  }

  function makeStoryPanel(target, labelText) {
    var panel = document.createElement("div");
    panel.className = "fr-dv-story";
    var title = document.createElement("div");
    title.className = "fr-dv-story-title";
    title.textContent = labelText + ":";
    panel.appendChild(title);
    target.appendChild(panel);
    return panel;
  }

  function addStoryLine(panel, line) {
    var text = line.replace(PLAIN_BULLET, "").trim();
    if (!text) return;
    var row = document.createElement("div");
    row.className = isStoryHead(text) ? "fr-dv-story-head" : "fr-dv-story-line";
    row.textContent = text;
    panel.appendChild(row);
  }

  function addPlainItem(panel, line) {
    var text = line.replace(PLAIN_BULLET, "").trim();
    if (!text) return;
    var item = document.createElement("div");
    item.className = "fr-plain-item";
    item.textContent = text;
    panel.appendChild(item);
  }

  function renderReadingLines(target, text) {
    target.innerHTML = "";
    var lines = text.split(/\n+/).filter(function (l) { return l.trim(); });
    var plain = null; // the conclusion panel, once its label line has been seen
    var story = null; // the plain-image panel, once its label line has been seen
    lines.forEach(function (line) {
      // Either label opens its own panel and takes everything after it. They never co-occur today
      // — the aspect readings end in "Nói gọn", the đại vận readings in the picture — but a later
      // label simply hands over, so a reading that grew both cannot glue one into the other.
      var told = line.match(STORY_LABEL);
      if (told) {
        plain = null;
        story = makeStoryPanel(target, told[1]);
        addStoryLine(story, told[2] || "");
        return;
      }
      if (!plain) {
        var label = line.match(PLAIN_LABEL);
        if (label) {
          story = null;
          plain = document.createElement("div");
          plain.className = "fr-plain";
          var title = document.createElement("div");
          title.className = "fr-plain-title";
          title.textContent = label[1] + ":";
          plain.appendChild(title);
          target.appendChild(plain);
          addPlainItem(plain, label[2] || "");
          return;
        }
      }
      if (story) {
        addStoryLine(story, line);
        return;
      }
      // The block closes the reading, so everything after the label belongs to it.
      if (plain) {
        addPlainItem(plain, line);
        return;
      }
      var item = document.createElement("div");
      item.className = "fr-daivan-item";
      // A civil year + can-chi marker ("2026 Bính Ngọ:"), an age range ("5-14 tuổi:"),
      // or a section label ("Lưu ý:" / "Notes:").
      var m = line.match(/^\s*[-•*]?\s*((?:[0-9]{3,4}\s+[^:：]+)|(?:[0-9]{1,3}\s*[-–]\s*[0-9]{1,3}(?:\s*(?:tuổi|years?(?:\s*old)?))?)|(?:Lưu ý|Ghi chú|Notes?))\s*[:：]\s*(.*)$/i);
      if (m) {
        item.innerHTML = '<span class="fr-daivan-age"></span>: ';
        item.querySelector(".fr-daivan-age").textContent = m[1].trim();
        if (m[2]) item.appendChild(document.createTextNode(m[2]));
      } else {
        item.textContent = line.replace(/^\s*[-•*]\s*/, "");
      }
      target.appendChild(item);
    });
    if (!lines.length) target.textContent = text;
  }

  function periodLabel(p) {
    var years = p.startYear && p.endYear ? " (" + p.startYear + "–" + p.endYear + ")" : "";
    return t("daivan.periodWord") + " " + p.index + " · " + p.startAge + "–" + p.endAge + " " +
      t("daivan.ageUnit") + years + " · " + t("daivan.palaceWord") + " " + p.palace;
  }

  // The period's four transformations, read from its OWN palace stem (Ngũ Hổ Độn). Shown under the
  // button so the reader can check the interpretation against the engine rather than taking it on
  // trust — this is the part a model is most likely to get wrong.
  function periodHoaLine(p) {
    if (!p.tuHoa || !p.tuHoa.length) return "";
    var parts = p.tuHoa.map(function (h) {
      if (!h.star) return "";
      return h.label.replace("Hóa ", "") + " " + tx(h.star) + (h.palace ? " (" + tx(h.palace) + ")" : "");
    }).filter(Boolean);
    if (!parts.length) return "";
    return t("daivan.hoaWord") + (p.can ? " (" + t("daivan.canWord") + " " + tx(p.can) + ")" : "") +
      ": " + parts.join(", ");
  }

  // A detail reading is one long call, and a bare spinner said nothing about which of the two waits
  // the reader was in: sitting in the client's AI queue behind two other sections, or actually being
  // written. Both are named here, and the step title is the content being produced, so the panel
  // reads the same way the summary panels do.
  function loadDaiVanDetail(period, body, toggle) {
    if (toggle.dataset.loaded === "1") return;
    toggle.dataset.loaded = "1";
    setButtonLoading(toggle, true);
    body.innerHTML = "";
    var steps = makeSteps(body);
    var stepId = "dv-detail";
    steps.add(stepId, t("step.daivanDetailYears"));
    steps.note(t("step.queued"));
    aiPost("/api/dai-van/detail", { chart: state.chart, index: period.index, lang: lang },
      {
        timeoutMs: 180000,
        priority: state.restoringProgress ? 4 : 20,
        onStart: function () { stepRunning(steps, stepId); steps.note(""); },
      })
      .then(function (res) {
        setButtonLoading(toggle, false);
        if (!res.ok) {
          toggle.dataset.loaded = "";
          body.innerHTML = '<p class="fr-note"></p>';
          body.querySelector("p").textContent = (res.data && res.data.message) || t("read.fail");
          return;
        }
        stepDone(steps, stepId);
        renderReadingLines(body, res.data.text);
      }).catch(function () {
        setButtonLoading(toggle, false);
        toggle.dataset.loaded = "";
        body.innerHTML = '<p class="fr-note">' + t("read.conn") + "</p>";
      });
  }

  // The overview block, placed above the periods. Replaces whatever placeholder is standing in for
  // it, so the panel can show the periods first and fill the reading in when it arrives.
  //
  // The reading is two layers: a short technical pass, then the same life retold as one picture
  // behind a "Nói bằng hình ảnh:" label. Everything from that label on is lifted into its own panel,
  // because the whole point of the second layer is that a reader can skip to it — rendered as more
  // identical <p>s it would be invisible.
  function renderDaiVanSummary(target, summary) {
    var old = target.querySelector(".fr-dv-summary");
    if (old) old.remove();
    if (!summary || !summary.trim()) return null;
    var sum = document.createElement("div");
    sum.className = "fr-dv-summary";
    var h = document.createElement("h4");
    h.textContent = t("daivan.summaryTitle");
    sum.appendChild(h);
    fillReadingBlock(sum, summary);
    target.insertBefore(sum, contentTop(target));
    return sum;
  }

  // The overview container, created once and then filled part by part. It is the same block
  // renderDaiVanSummary builds in one go — the parts path just writes into it as each call lands.
  function daiVanSummaryBox(target) {
    var box = target.querySelector(".fr-dv-summary");
    if (box) return box;
    box = document.createElement("div");
    box.className = "fr-dv-summary";
    var h = document.createElement("h4");
    h.textContent = t("daivan.summaryTitle");
    box.appendChild(h);
    target.insertBefore(box, contentTop(target));
    return box;
  }

  // One part's place inside that container. A part can land before an earlier one does, so each
  // keeps its own position rather than being appended where it arrived — the decades must read in
  // order however the calls come back.
  function daiVanPartSlot(box, part) {
    var slot = box.querySelector('.fr-dv-part[data-part="' + cssEscape(part.id) + '"]');
    if (slot) return slot;
    slot = document.createElement("div");
    slot.className = "fr-dv-part";
    slot.setAttribute("data-part", part.id);
    slot.setAttribute("data-order", part.order);
    var existing = box.querySelectorAll(".fr-dv-part");
    var anchor = null;
    for (var i = 0; i < existing.length; i++) {
      if (parseInt(existing[i].getAttribute("data-order"), 10) > part.order) {
        anchor = existing[i];
        break;
      }
    }
    box.insertBefore(slot, anchor);
    return slot;
  }

  // Render one block of overview prose: paragraphs, each đại vận's lead marked up, and everything
  // from a "Nói bằng hình ảnh:" label lifted into its own panel — the whole point of that second
  // layer is that a reader can skip to it, and as more identical <p>s it would be invisible.
  function fillReadingBlock(container, text) {
    var story = null;
    String(text || "").split(/\n+/).forEach(function (para) {
      var line = para.trim();
      if (!line) return;
      if (!story) {
        var told = line.match(STORY_LABEL);
        if (told) {
          story = makeStoryPanel(container, told[1]);
          addStoryLine(story, told[2] || "");
          return;
        }
      }
      if (story) {
        addStoryLine(story, line);
        return;
      }
      var p = document.createElement("p");
      var lead = line.match(PERIOD_LEAD);
      if (lead) {
        var mark = document.createElement("span");
        mark.className = "fr-dv-lead";
        mark.textContent = lead[1].trim() + ":";
        p.appendChild(mark);
        if (lead[2]) p.appendChild(document.createTextNode(" " + lead[2]));
      } else {
        p.textContent = line;
      }
      container.appendChild(p);
    });
    return container;
  }

  // One expandable button per period (server-side: every period beginning at or before age 80, each
  // showing its full ten-year span, matching the đại hạn printed in the chart cells). This is pure
  // chart maths — no model call — so it is drawn before the overview is asked for.
  function renderDaiVanPeriods(target, periods) {
    if (!periods || !periods.length) return;
    var place = function (node) { target.appendChild(node); };
    var hint = document.createElement("p");
    hint.className = "fr-note fr-dv-hint";
    hint.textContent = t("daivan.detailHint");
    place(hint);

    periods.forEach(function (period) {
      var wrap = document.createElement("div");
      wrap.className = "fr-dv-period";
      wrap.setAttribute("data-period", period.index);

      var toggle = document.createElement("button");
      toggle.type = "button";
      toggle.className = "fr-dv-toggle";
      toggle.setAttribute("aria-expanded", "false");
      var lbl = document.createElement("span");
      lbl.className = "fr-dv-label";
      lbl.textContent = periodLabel(period);
      var caret = document.createElement("span");
      caret.className = "fr-dv-caret";
      caret.setAttribute("aria-hidden", "true");
      caret.textContent = "▾";
      toggle.appendChild(lbl);
      toggle.appendChild(caret);

      var body = document.createElement("div");
      body.className = "fr-dv-body";
      body.hidden = true;

      var hoaLine = periodHoaLine(period);
      var hoa = null;
      if (hoaLine) {
        hoa = document.createElement("p");
        hoa.className = "fr-dv-hoa";
        hoa.textContent = hoaLine;
      }

      toggle.addEventListener("click", function () {
        var open = body.hidden;
        body.hidden = !open;
        toggle.setAttribute("aria-expanded", open ? "true" : "false");
        wrap.classList.toggle("is-open", open);
        if (open) { markPeriodViewed(period.index); loadDaiVanDetail(period, body, toggle); }
      });

      wrap.appendChild(toggle);
      if (hoa) wrap.appendChild(hoa);
      wrap.appendChild(body);
      place(wrap);
    });
  }

  function sendChat() {
    var input = $("fr-chat-input");
    var q = input.value.trim();
    if (!q) return;
    input.value = "";
    appendMsg("user", q);
    state.chatHistory.push({ role: "user", content: q });

    var thinking = appendMsg("ai", t("chat.thinking"));
    var sendButton = $("fr-chat-send");
    setButtonLoading(sendButton, true);
    aiPost("/api/chat", {
      chart: state.chart,
      question: q,
      history: state.chatHistory.slice(0, -1),
      lang: lang,
    }, { timeoutMs: 90000, priority: 25 }).then(function (res) {
      var answer = res.ok ? res.data.answer : ((res.data && res.data.message) || t("chat.fail"));
      thinking.textContent = answer;
      setButtonLoading(sendButton, false);
      if (res.ok) state.chatHistory.push({ role: "assistant", content: answer });
    }).catch(function () {
      setButtonLoading(sendButton, false);
      thinking.textContent = t("err.conn");
    });
  }

  function appendMsg(role, text) {
    var log = $("fr-chat-log");
    var msg = document.createElement("div");
    msg.className = "fr-msg " + (role === "user" ? "fr-msg-user" : "fr-msg-ai");
    msg.textContent = text;
    log.appendChild(msg);
    log.scrollTop = log.scrollHeight;
    return msg;
  }

  // --- Boot --------------------------------------------------------------

  function initSavedFilter() {
    var input = $("fr-saved-filter");
    var clearBtn = $("fr-saved-filter-clear");
    var prev = $("fr-saved-prev");
    var next = $("fr-saved-next");
    if (input) {
      input.addEventListener("input", function () {
        state.savedFilter = input.value || "";
        state.savedPage = 1;
        renderSaved();
      });
    }
    if (clearBtn) {
      clearBtn.addEventListener("click", function () {
        state.savedFilter = "";
        state.savedPage = 1;
        if (input) { input.value = ""; input.focus(); }
        renderSaved();
      });
    }
    if (prev) {
      prev.addEventListener("click", function () {
        if (state.savedPage > 1) { state.savedPage--; renderSaved(); }
      });
    }
    if (next) {
      next.addEventListener("click", function () {
        state.savedPage++;
        renderSaved();
      });
    }
  }

  function init() {
    applyI18n();
    var group = $("fr-lang");
    if (group) {
      group.addEventListener("click", function (e) {
        var btn = e.target.closest(".fr-lang-btn");
        if (btn) setLang(btn.getAttribute("data-lang"));
      });
    }
    initInput();
    initConfirm();
    initReadings();
    initExport();
    initShare();
    initPdf();
    initSave();
    initSavedFilter();
    initCompare();
    loadConfig();
    $("fr-restart").addEventListener("click", function () {
      show("input");
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
