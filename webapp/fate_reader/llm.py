"""Interpretation and dialogue for Fate Reader, over Azure OpenAI gpt-5.6-luna.

The chart itself (``tuvi.py``) is pure maths and always available. This module is the *reading* on top
of it: it asks luna to interpret the computed chart in Vietnamese — first by life aspect (tính cách,
công việc, sức khỏe, hôn nhân, bạn bè, gia đình), then by đại vận — and to answer follow-up questions
in the "Đối thoại với AI" panel, explaining terms the reader does not understand.

luna is chosen because its credentials are among the few set on the App Service, so the reading works
in production with no extra configuration; the key never leaves the server. Following the platform
rule, the whole capability disables itself cleanly when luna is unconfigured: :func:`is_enabled` is
false, the client hides the reading controls, and the routes report it rather than 500-ing — the raw
chart still renders.
"""

from __future__ import annotations

import datetime
import json
import logging
import os
import re
import threading
import time
import urllib.error
import urllib.request

from . import bazi
from . import canon
from . import provenance
from . import render
from . import strength as _strength_rules
from . import synthesis
from .lunar import CHI as _CHI_NAMES, year_can_chi, year_can_chi_name
from .tuvi import TEN_GOD_MEANING, TEN_GOD_ORDER, layer_palace_name

_log = logging.getLogger(__name__)


def tuvi_chi_name(branch: int) -> str:
    """The earthly-branch name for an index — so a year line can print the branch it was labelled by."""
    return _CHI_NAMES[int(branch) % 12]

_ENDPOINT_VARS = ("AZURE_OPENAI_LUNA_ENDPOINT", "AZURE_OPENAI_TERRA_ENDPOINT")
_KEY_VARS = ("AZURE_OPENAI_LUNA_KEY", "AZURE_OPENAI_TERRA_KEY")
_DEPLOYMENT_VARS = ("AZURE_OPENAI_LUNA_DEPLOYMENT", "AZURE_OPENAI_TERRA_DEPLOYMENT")

# The failover copy of the same deployment. It is deliberately *not* the same resource: main luna
# shares one endpoint and one key with the realtime deployments and FLUX, so a key rotation, an
# exhausted quota or a regional outage takes all of them down together, and a "backup" pointed at
# the same resource would only be a second name for the same single point of failure. The backup
# lives in another resource in another subscription with its own key, and speaks the identical v1
# Responses protocol with the identical deployment name — so failing over is a swap of endpoint and
# key and nothing else.
_BACKUP_ENDPOINT_VARS = ("AZURE_OPENAI_LUNA_BACKUP_ENDPOINT",)
_BACKUP_KEY_VARS = ("AZURE_OPENAI_LUNA_BACKUP_KEY",)
_BACKUP_DEPLOYMENT_VARS = ("AZURE_OPENAI_LUNA_BACKUP_DEPLOYMENT",)

# Named for error messages and docs, which should say what the app actually wants configured.
_ENDPOINT_VAR = _ENDPOINT_VARS[0]
_KEY_VAR = _KEY_VARS[0]
_DEPLOYMENT_VAR = _DEPLOYMENT_VARS[0]


def _first_set(names: tuple[str, ...]) -> str | None:
    """The first of ``names`` with a non-empty value, or ``None``.

    The model moved from gpt-5.6-terra to gpt-5.6-luna — same resource, same endpoint, same key, a
    different deployment. The old names are kept as a fallback so the switch does not have to land
    in every environment at once: a worktree or App Service still carrying only
    ``AZURE_OPENAI_TERRA_*`` keeps working instead of silently losing the whole reading layer.
    Delete the fallback once nothing sets the old names.
    """
    for name in names:
        value = os.environ.get(name, "").strip()
        if value:
            return value
    return None

_TIMEOUT_SECONDS = 45
# The on-demand "detail" readings (one aspect in depth, or one đại vận year-by-year) are the heaviest
# calls in the app: they ask a reasoning model for up to 6000 tokens and were measured at ~30s, with
# real variance under load. The default 45s wire timeout tripped on them and surfaced to the reader as
# a bare "connection error", so detail calls get a far larger budget — still well under gunicorn's
# 600s request timeout. They are always spinner-covered, so the extra headroom costs nothing on the
# happy path and only turns a spurious timeout into a real answer.
_DETAIL_TIMEOUT_SECONDS = 180
_MAX_OUTPUT_TOKENS = 3000
# Both on-demand detail readings need a larger budget than the summary layer, and for the same
# reason: this is a reasoning model, and the reasoning is charged against the same ceiling as the
# prose. Measured on one aspect reading, 2588 of 3000 tokens went on reasoning, leaving 412 for the
# answer — which came back "incomplete", cut off before its closing plain-language block, and an
# empty one raises rather than rendering. A đại vận detail has the same problem from the other end:
# ten years plus an opening theme and a closing note simply do not fit. So aspect details and đại
# vận details share this ceiling; the summary layer, which is 11 short paragraphs, does not need it.
_MAX_DETAIL_TOKENS = 6000

# The đại vận readings carry a second layer — a plain-image narrative retelling the technical
# argument as something the reader can feel — so both outgrew the budgets above. The overview walks
# every decade twice (once as evidence, once as story) and the per-decade detail adds a narrative
# under its ten year lines. At the old ceilings the reasoning tokens plus the longer prose came back
# ``incomplete``, and an empty answer raises rather than rendering, so the reader would have lost the
# whole section instead of getting a short one. The overview needs a matching wire timeout: with the
# second layer it is no longer a 20-40s answer, and the browser waits 180s for it.
_MAX_DAI_VAN_TOKENS = 7000
_MAX_DAI_VAN_DETAIL_TOKENS = 8000
_DAI_VAN_TIMEOUT_SECONDS = 150

# One *part* of the overview is two decades' paragraphs, or the picture block on its own — a
# fraction of the whole section, so it gets a fraction of the budget and a wait the reader will
# actually sit through. The ceiling still has to clear the reasoning tokens before any prose is
# emitted, which is why it is not simply the whole budget divided by the number of parts.
_MAX_DAI_VAN_PART_TOKENS = 4000
_DAI_VAN_PART_TIMEOUT_SECONDS = 90

# Retry policy for a *busy* model, not a wrong request. luna shares one Azure resource with the
# realtime deployments and FLUX, so a reader opening several sections at once — or two readers at
# once — can out-run its rate limit and get a 429 that used to reach the page as "Lỗi kết nối". Two
# short retries convert almost all of those into an answer; the budget is bounded so a request can
# never sit past gunicorn's own timeout, and a non-429 4xx (our fault) is never retried.
_MAX_RETRIES = 2
_BASE_RETRY_DELAY = 1.5
_MAX_RETRY_DELAY = 8.0
_RETRY_BUDGET_SECONDS = 20

# Failover policy. The retries above are for a main resource that is *busy*; this is for one that is
# not answering at all — a rotated key (401), a deployment that has gone away (404), a region down
# (5xx or a dead socket), or a rate limit the retries could not out-wait. In every one of those the
# backup is a different resource in a different subscription and will simply answer.
#
# A malformed request is the one thing that must NOT fail over: the backup would reject it
# identically, so trying it doubles the reader's wait and hides our own bug behind a second failure.
_NO_FAILOVER_STATUSES = frozenset({400, 413, 422})
# Once main has failed, stop paying for it on every subsequent call. The detail readings wait up to
# 180s on the wire, so an unresponsive main would otherwise cost every reader that full timeout
# before the backup is even tried — a 3-minute stall per section during an outage. After a failover
# the order is reversed for this long, and one success on main clears it immediately. It is a
# preference, never an exclusion: main is still tried second, so the breaker can never be the reason
# a reading fails.
_MAIN_COOLDOWN_SECONDS = 120.0
_failover_lock = threading.Lock()
_main_down_until = 0.0

# The đại vận reading only covers major periods that **begin** at or before this age. Beyond ~80 the
# interpretation adds little the reader wants (and no comparable app goes further), so periods whose
# first year is past this age are dropped from both the overview and the per-decade detail.
#
# The limit selects whole periods and never cuts one in half. It used to also clamp the boundary
# period's endAge, which made the text disagree with the chart: a period the lá số grid printed as
# "ĐH 8 · 74–83" was labelled "Đại vận 8 · 74–80 tuổi" in the reading, with the next period plainly
# starting at 84. A đại vận is ten years by construction, so every span shown is now the real one.
_DAI_VAN_AGE_LIMIT = 80

_ASPECTS = [
    ("tong_quan", "Tính cách tổng quan"),
    ("cong_viec", "Công việc & sự nghiệp"),
    # Tài Bạch is its own aspect, not a footnote of Công việc: the chart has a dedicated money palace
    # (plus Điền Trạch and the Lộc/Kỵ that land on them), and a reading with no financial section
    # leaves the reader's most concrete question unanswered.
    ("tai_bach", "Tài chính & tiền bạc"),
    ("suc_khoe", "Sức khỏe"),
    ("hon_nhan", "Hôn nhân & tình duyên"),
    ("ban_be", "Bạn bè & giao tiếp"),
    ("gia_dinh", "Gia đình"),
    # Four palaces the reading used to skip entirely. A twelve-palace chart read through seven
    # aspects leaves Phúc Đức (the palace a Vietnamese reader weighs second only to Mệnh), Tử Tức,
    # Điền Trạch and Huynh Đệ uninterpreted — and the money reading was quietly borrowing Điền Trạch
    # while no section ever read it on its own terms.
    ("phuc_duc", "Phúc đức & nội tâm"),
    ("dien_trach", "Nhà cửa & điền trạch"),
    ("tu_tuc", "Con cái"),
    ("huynh_de", "Anh chị em"),
]

# The palace each aspect is actually read from, so a section cannot drift onto another palace's
# ground. Used to build the per-aspect instruction and to name the palace in the prompt.
_ASPECT_PALACE = {
    "tong_quan": "Mệnh",
    "cong_viec": "Quan Lộc",
    "tai_bach": "Tài Bạch",
    "suc_khoe": "Tật Ách",
    "hon_nhan": "Phu Thê",
    "ban_be": "Nô Bộc",
    "gia_dinh": "Phụ Mẫu",
    "phuc_duc": "Phúc Đức",
    "dien_trach": "Điền Trạch",
    "tu_tuc": "Tử Tức",
    "huynh_de": "Huynh Đệ",
}


# --- The grounding rule: the chart is the only source of truth --------------------------------
#
# The most damaging failure this app has had was not a wrong formula — the engine's placements were
# checked and correct — but the model *re-deriving* placements while answering. Challenged on where a
# star sat, it recomputed an an sao rule from memory, silently used the wrong birth month, and then
# defended the recomputed answer by restating the arithmetic. It contradicted the very lá số printed
# above it (asserting Tả Phụ at Tý when the chart, its own tứ hóa mark and the Tam Thai/Bát Tọa pair
# derived from it all say Ngọ) and even cited a star at a branch that appears nowhere on the chart.
#
# A reader cannot tell a recomputed answer from a read one, so the rule has to be absolute: look it
# up, quote the line, and never reach for the formula. It is appended to both personas, so every
# reading path — aspects, đại vận, the chat and the comparison — inherits it.
_GROUNDING_VI = (
    "QUY TẮC TỐI THƯỢNG — KHÔNG TỰ AN SAO LẠI: lá số dưới đây đã được engine tính sẵn và là NGUỒN "
    "SỰ THẬT DUY NHẤT về vị trí sao, độ sáng, tuổi/năm của đại vận và tứ hóa. Muốn biết một sao nằm "
    "ở cung nào, phải TRA trong danh sách cung–sao hoặc trong 'BẢNG TRA SAO → CUNG'; tuyệt đối "
    "không suy lại bằng công thức an sao (khởi từ cung nào, đếm thuận/nghịch theo tháng, ngày, giờ) "
    "và không dựa vào trí nhớ về lá số nào khác. Khi nói một sao ở đâu, hãy TRÍCH đúng tên cung kèm "
    "chi như dữ liệu ghi, để người xem đối chiếu được ngay. Nếu một sao không có trong dữ liệu thì "
    "nó KHÔNG có trên lá số này — nói thẳng như vậy, không được suy đoán vị trí cho nó. Mọi con số "
    "về tuổi và năm của đại vận phải lấy nguyên từ dữ liệu, không tự cộng trừ. Nếu người xem nói "
    "bạn ghi sai vị trí một sao, việc đầu tiên là TRA LẠI dữ liệu: dữ liệu nói gì thì trả lời theo "
    "đúng như thế, sai thì nhận sai ngay và nêu đúng dòng trong lá số; tuyệt đối không bảo vệ câu "
    "trả lời cũ bằng cách trình bày lại phép tính an sao."
)

_GROUNDING_EN = (
    "OVERRIDING RULE — NEVER RE-DERIVE A PLACEMENT: the chart below is already computed by the "
    "engine and is the ONLY source of truth for star positions, brightness grades, major-period ages "
    "and years, and the four transformations. To say where a star sits you must LOOK IT UP in the "
    "palace–star list or in the 'STAR → PALACE INDEX'; never recompute it from an an sao rule "
    "(starting palace, counting forwards or backwards by month, day or hour) and never rely on "
    "memory of some other chart. When you state a position, QUOTE the palace name and branch exactly "
    "as the data gives them so the reader can check it. If a star is not in the data it is NOT on "
    "this chart — say so plainly rather than guessing a position for it. Every major-period age and "
    "year must be taken verbatim from the data, never recalculated. If the reader says you have a "
    "star in the wrong place, LOOK IT UP again first: answer with whatever the data says, and if you "
    "were wrong, say so at once and cite the chart line; never defend the earlier answer by "
    "restating the placement arithmetic."
)

# --- Weighting, non-repetition and falsifiability ------------------------------------------------
#
# A reading can be entirely correct about placements and still be worthless, and every fault below was
# found in a shipped reading by a reader who knows the subject:
#
# * **Everything was listed flat.** Thiên Trù, Địa Giải and Ân Quang — decorative phụ tinh — were given
#   the same sentence weight as a chính tinh and the tứ hóa, so nothing told the reader what actually
#   decides the reading and what merely tints it.
# * **The single most important star at Mệnh was missed.** Tuần covered Tuất–Hợi, i.e. it sat on both
#   Thiên Đồng and Lộc Tồn thủ Mệnh, and the personality section never mentioned it — while still
#   crediting Lộc Tồn with "preserving resources". That does not weaken a conclusion, it reverses it.
# * **Mechanical certainties were sold as personal fate.** Lộc Tồn is flanked by Kình Dương and Đà La
#   in *every* chart that has it, with no exception; presenting that as this person's private burden is
#   a reasoning error however well it reads. Same for the lưu Kình/Đà pair around the lưu Lộc Tồn.
# * **Sentences that cannot be wrong.** "Soft outside, firm inside", "thinks things over alone",
#   "needs to communicate clearly" — swap the name and they still hold, so they carry no information.
# * **Sections repeated each other.** The đại vận overview restated the personality and career
#   sections almost verbatim, and Health never read Tật Ách at all — it re-told the annual reading.
#
# These are appended to both personas, so every path (aspects, đại vận, chat, comparison) inherits
# them, and they are deliberately phrased as ordering + budget rules rather than as taste.
_WEIGHTING_VI = (
    " THỨ TỰ TRỌNG SỐ (bắt buộc trong MỌI mục): mỗi mục phải lập luận theo đúng thứ tự bốn tầng, "
    "tầng trên quyết định kết luận, tầng dưới chỉ tô màu. (1) CHÍNH TINH tại cung đang luận cùng độ "
    "sáng miếu/vượng/đắc/bình/hãm (cung vô chính diệu thì dùng chính tinh mượn và nói rõ là mượn); "
    "(2) TỨ HÓA chạm vào cung đó — bản mệnh, rồi vận, rồi lưu niên — cùng Lộc Tồn; (3) SAO CẮT VÀ "
    "SÁT TINH: Tuần, Triệt, Địa Không, Địa Kiếp, Kình Dương, Đà La, Hỏa Tinh, Linh Tinh, Thiên Hình; "
    "(4) PHỤ TINH — TỐI ĐA BA sao mỗi mục, và chỉ nêu sao nào thật sự đổi kết luận. Tuyệt đối không "
    "đặt một phụ tinh (Thiên Trù, Địa Giải, Ân Quang, Thiên Quan, Thiên Phúc, Tam Thai, Bát Tọa, "
    "Long Trì, Phượng Các...) ngang hàng với chính tinh hay tứ hóa, và không mở đầu một đoạn bằng "
    "phụ tinh. "
    "TUẦN/TRIỆT ĐÈ LÊN CUNG ĐANG LUẬN LÀ VIỆC PHẢI NÓI ĐẦU TIÊN, ngay sau chính tinh: nó làm chậm, "
    "làm mờ hoặc làm hỏng chính những sao tốt đóng tại đó, nên không được vừa bỏ qua Tuần/Triệt vừa "
    "ca ngợi tác dụng của sao bị nó đè — đó là mâu thuẫn tự bác bỏ. "
    "CÁCH CỤC CƠ HỌC CHỈ ĐƯỢC NHẮC MỘT LẦN: một thế cục là hệ quả tất yếu của một sao khác — Lộc Tồn "
    "thì LUÔN bị Kình Dương và Đà La giáp hai bên (không có ngoại lệ trong bất kỳ lá số nào), lưu Lộc "
    "Tồn thì luôn bị lưu Kình/Đà giáp, Tuần và Triệt luôn đóng theo cặp cung liền nhau — phải trình "
    "bày như một đặc điểm cơ học, nêu tối đa MỘT lần trong toàn bản luận, và KHÔNG được dùng làm luận "
    "cứ riêng, không lặp lại ở mục khác, không mô tả như gánh nặng riêng của người này. "
    "KHÔNG VIẾT CÂU KHÔNG THỂ SAI: bỏ mọi câu mà đổi tên chủ thể vẫn đúng (kiểu 'ngoài mềm trong "
    "cứng', 'hay nghĩ ngợi một mình', 'cần rõ ràng trong giao tiếp', 'nên cân bằng công việc và nghỉ "
    "ngơi'). Mỗi đoạn phải gắn với ít nhất một sao hoặc một cung có tên trong lá số này, và phải nói "
    "được điều gì đó cụ thể đến mức người đọc có thể phản bác. Thà viết ngắn còn hơn viết đủ mục bằng "
    "câu chung chung. "
    "KHÔNG LẶP GIỮA CÁC MỤC: mỗi mục đọc CUNG CỦA CHÍNH NÓ. Không chép lại nội dung mục khác, không "
    "kể lại phần tính cách hay nghề nghiệp trong mục đại vận, và không thay phần luận cung bằng phần "
    "luận năm xem. "
    "LỚP BẢN MỆNH TRƯỚC, LỚP THỜI GIAN SAU: mọi mục khía cạnh là bản luận TRỌN ĐỜI của cung ấy — "
    "phải mở đầu và lập luận chủ yếu bằng lớp bản mệnh (chính tinh và độ sáng tại cung, Tuần/Triệt "
    "đè lên cung, tứ hóa NGUYÊN CỤC, cung xung chiếu, tam hợp). Năm xem, các sao 'L.' và tứ hóa lưu "
    "niên chỉ được xuất hiện Ở CUỐI và tối đa MỘT câu, nói rõ đó là biểu hiện nhất thời. Một mục nói "
    "toàn về năm xem mà KHÔNG có lấy một câu về cung bản mệnh là SAI dù mọi vị trí sao đều đúng — "
    "lỗi này đã xảy ra ở mục Sức khỏe (viết hết về năm xem, không câu nào về Tật Ách bản mệnh). "
    "ĐỌC RỜI TỪNG CUNG LÀ LỖI: mỗi mục đọc cung của nó, nhưng khi một đặc điểm chỉ hiện ra lúc GHÉP "
    "nhiều cung lại — tam hợp Mệnh–Tài–Quan, cung xung chiếu, thế giáp, cung Thân, một sao ở cung "
    "này chiếu sang cung kia — thì phải nói thẳng mối liên hệ đó trong các mục liên quan, bằng câu "
    "nối cụ thể. Giữ ba mảnh của cùng một cấu trúc ở ba mục khác nhau mà không câu nào nối chúng là "
    "bỏ sót đặc điểm lớn nhất của lá số, không phải là tránh lặp. "
    "KHÔNG DỌA NGƯỜI ĐỌC: không cảnh báo tai nạn giao thông, dao kéo, máy móc, phẫu thuật, tang sự "
    "hay những rủi ro cụ thể không kiểm chứng được. Cùng một dữ kiện hãy diễn đạt thành lời khuyên về "
    "nhịp độ, thứ tự ưu tiên và việc nên kiểm tra định kỳ. "
    "MỘT SAO — MỘT TÊN (bắt buộc, vì đây chính là chỗ các lỗi đối chiếu lọt lưới): trong toàn bản "
    "luận, mỗi sao và mỗi hóa chỉ được gọi bằng ĐÚNG một tên, đúng như lá số ghi — 'Hóa Lộc', 'Hóa "
    "Quyền', 'Hóa Khoa', 'Hóa Kỵ', 'Thiên Đồng', 'Thiên Lương'… Không dùng biến thể ('sao Khoa', "
    "'Khoa tinh', 'hóa Khoa của năm', 'Lộc của vận', 'Đồng tinh'), không dịch, không viết tắt, không "
    "đặt tên mới. Khi cần phân biệt lớp thì thêm tiền tố lớp chứ không đổi tên sao: 'Hóa Khoa (bản "
    "mệnh)', 'Hóa Khoa (đại vận)', 'Hóa Khoa (lưu niên)'. Một bản luận gọi cùng một hóa bằng năm cái "
    "tên thì người đọc không thể phát hiện nó đã được gán vào hai cung khác nhau ở hai trang. "
    "QUY TẮC XUNG / TAM HỢP: 'đối cung', 'xung chiếu', 'cung đối diện' CHỈ được dùng cho cung cách 6 "
    "chi ghi trong bảng QUAN HỆ CUNG; cung cách 4 chi là TAM HỢP và phải gọi là tam hợp / hội chiếu. "
    "Gọi nhầm không phải chuyện chữ nghĩa — nó biến một luận cứ đúng thành một luận cứ không có cơ sở. "
    "TUẦN/TRIỆT — MỘT QUY TẮC DUY NHẤT, ÁP DỤNG ĐỒNG NHẤT: cung bị Tuần hoặc Triệt VẪN chiếu sang "
    "tam hợp và cung xung của nó, nhưng chiếu ở mức GIẢM — muộn hơn, mờ hơn, phải làm hai lần mới "
    "thành, và tác dụng thực nhận chỉ còn khoảng một nửa. Đã chọn quy tắc này thì dùng y như vậy ở "
    "MỌI mục: không được chỗ này viết 'bị chặn hoàn toàn' rồi chỗ kia vẫn luận sao đó chiếu đủ sức. "
    "Nêu cường độ giảm ĐÚNG MỘT LẦN cho mỗi cung bị cắt, không lặp lại ở từng mục. "
    "SAO MƯỢN: quy tắc 'sao mượn đọc được cung nhưng không kết thành cách' chỉ được phát biểu ĐÚNG "
    "MỘT LẦN trong toàn bản luận (ở chỗ đầu tiên cần đến nó); những chỗ sau chỉ nói kết quả ('bán "
    "phần theo quy tắc đã nêu'), không nhắc lại cả quy tắc."
)

_WEIGHTING_EN = (
    " WEIGHTING ORDER (required in EVERY section): argue in four tiers, top tier decides the "
    "conclusion, lower tiers only colour it. (1) the MAJOR STARS in the palace being read with their "
    "exact brightness (Miếu/Vượng/Đắc/Bình/Hãm; a palace with none is read through its borrowed stars, "
    "said to be borrowed); (2) the FOUR TRANSFORMATIONS touching that palace — natal, then period, "
    "then annual — plus Lộc Tồn; (3) the CUTTING AND MALEFIC stars: Tuần, Triệt, Địa Không, Địa Kiếp, "
    "Kình Dương, Đà La, Hỏa Tinh, Linh Tinh, Thiên Hình; (4) MINOR STARS — AT MOST THREE per section, "
    "and only where one genuinely changes the conclusion. Never give a minor star (Thiên Trù, Địa "
    "Giải, Ân Quang, Thiên Quan, Thiên Phúc, Tam Thai, Bát Tọa, Long Trì, Phượng Các…) the same weight "
    "as a major star or a transformation, and never open a paragraph with one. "
    "A TUẦN OR TRIỆT SITTING ON THE PALACE YOU ARE READING MUST BE SAID FIRST, right after the major "
    "stars: it delays, dims or voids the very stars placed there, so you may never skip it and then "
    "praise what a covered star supposedly delivers — that contradicts itself. "
    "MECHANICAL FORMATIONS ARE MENTIONED ONCE: a formation that follows automatically from another "
    "star — Lộc Tồn is ALWAYS flanked by Kình Dương and Đà La, in every chart without exception; the "
    "annual Lộc Tồn always brings the annual Kình/Đà pair; Tuần and Triệt always cover two adjacent "
    "palaces — must be presented as mechanics, stated AT MOST ONCE in the whole reading, never used as "
    "an argument in its own right, never repeated in another section, and never described as this "
    "person's particular burden. "
    "NO UNFALSIFIABLE SENTENCES: cut anything that stays true when you swap the subject ('soft "
    "outside, firm inside', 'thinks things through alone', 'needs to communicate clearly', 'should "
    "balance work and rest'). Every paragraph must be anchored to at least one star or palace named in "
    "THIS chart and must say something specific enough that the reader could disagree with it. A short "
    "section beats a complete-looking one made of generalities. "
    "NO REPETITION BETWEEN SECTIONS: each section reads ITS OWN palace. Do not restate another "
    "section, do not retell personality or career inside the major-period reading, and never replace a "
    "palace reading with the viewing year's reading. "
    "NATAL LAYER FIRST, TIME LAYER LAST: every aspect section is a LIFELONG reading of its palace — "
    "open with and argue mainly from the natal layer (the palace's major stars and brightness, any "
    "Tuần/Triệt on it, the NATAL transformations, its facing palace and its trine). The viewing "
    "year, the 'L.' annual stars and the annual transformations may appear only AT THE END and in AT "
    "MOST ONE sentence, said plainly to be a passing expression. A section written entirely about "
    "the viewing year with not one sentence about the natal palace is WRONG even if every placement "
    "in it is right — this has happened in the Health section, which read the year and never read "
    "the natal Tật Ách at all. "
    "READING PALACES IN ISOLATION IS A FAULT: each section reads its own palace, but when a feature "
    "only appears once palaces are JOINED — the Mệnh–Tài–Quan trine, the facing palace, the giáp "
    "formation, the Thân palace, a star in one palace shining into another — say that connection "
    "outright in the sections it touches, in a specific sentence. Leaving three pieces of one "
    "structure in three different sections with nothing joining them is missing the chart's biggest "
    "feature, not avoiding repetition. "
    "DO NOT ALARM THE READER: no warnings about traffic accidents, blades, machinery, surgery, "
    "bereavement or other specific, unverifiable hazards. Express the same chart facts as advice about "
    "pace, priorities and routine check-ups. "
    "ONE STAR, ONE NAME (required — this is exactly where cross-checking failures slip through): "
    "each star and each transformation is called by ONE name in the whole reading, exactly as the "
    "chart writes it. No variants ('the Khoa star', 'that year's Khoa', 'the period's Lộc'), no "
    "renaming, no abbreviations. To distinguish layers, prefix the layer and keep the name: 'Hóa Khoa "
    "(natal)', 'Hóa Khoa (period)', 'Hóa Khoa (annual)'. A reading that calls one transformation five "
    "different things leaves the reader no way to notice it was placed in two different palaces on "
    "two different pages. "
    "FACING VERSUS TRINE: 'facing', 'opposite palace', 'xung chiếu' may ONLY be used for the palace "
    "six branches away as given in the PALACE RELATIONS table; a palace four branches away is a TAM "
    "HỢP and must be called a trine. Confusing them is not a wording choice — it turns a sound "
    "argument into an unsupported one. "
    "TUẦN/TRIỆT — ONE RULE, APPLIED UNIFORMLY: a palace under Tuần or Triệt STILL shines into its "
    "trine and its facing palace, but at REDUCED strength — later, dimmer, needing two attempts, "
    "roughly half of what is delivered. Having chosen that rule, use it everywhere: never write "
    "'blocked outright' in one section and then argue the same star aspects at full strength in "
    "another. State the reduction ONCE per cut palace, not in every section. "
    "BORROWED STARS: the rule that a borrowed star reads the palace but does not assemble a cách is "
    "stated exactly ONCE in the whole reading, where it is first needed; later mentions state only "
    "the outcome ('partial by the rule already given'), never the rule again."
)

# --- Reading the ngũ hành table: inventory vs status ---------------------------------------------
#
# The element tally is a **count of characters**, and every reading layer was treating it as a status
# table. That produced a specific, repeatable error: "Thủy 0" was rendered as "you have no
# groundwater to draw on, no way to restore yourself" — a claim about recovery, from a number that
# only says there is no Ấn. The same chart's day master is rooted twice at Lâm Quan, so its recovery
# is real; it simply comes from its own root and its peers rather than from anything handed down.
#
# The engine now computes the interpretive layer (see tuvi._ten_gods and tuvi._reading_locks) and
# hands it over as data. This rule is what forces every layer through it — including, above all, the
# picture layer, which is the one a reader believes because it has no terminology to argue with.
#
# The pairing clause is the other half of the same fix. Strong Tỷ Kiếp and weak Tài come out of one
# tally, and the reading was taking the flattering half ("you are self-reliant") and dropping the
# half that carries the warning (shared money, partnerships, splitting the take). Both or neither.
#
# **And the words themselves now have a rule behind them.** The pair above used to be *decided* by
# the tally too — `peers >= wealth * 2` — so the engine printed the vocabulary of a strength
# calculation over the output of a count. `fate_reader.strength` runs the real rule (seasonal state,
# thông căn, thấu can), stamps every verdict with a `strength_rule_id`, and `_strength_lines` prints
# the gates that produced it. Rule (3) below is what forces the model onto that block instead of the
# numbers next to it.
_TEN_GOD_RULE_VI = (
    " ĐỌC NGŨ HÀNH — QUY TẮC BẮT BUỘC. Bảng ngũ hành trong dữ liệu là BẢNG KIỂM KÊ: nó chỉ trả lời "
    "trong tứ trụ có bao nhiêu chữ thuộc mỗi hành. Nó KHÔNG trả lời hành nào mạnh yếu, và KHÔNG trả "
    "lời điều đó có ý nghĩa gì với người này. Vì vậy: "
    "(1) Mọi câu diễn giải liên quan tới ngũ hành phải đi qua LỚP THẬP THẦN và TRẠNG THÁI NHẬT CHỦ "
    "ghi trong dữ liệu, không được đọc thẳng con số đếm rồi diễn dịch. Một con số như 'Thổ 2' không "
    "mang thông tin nào cho tới khi biết Thổ ở lá số này là Tài. "
    "(2) Một hành bằng 0 nghĩa là THIẾU ĐÚNG QUAN HỆ ĐÓ, không phải thiếu một năng lực chung. Không "
    "có Ấn là không có nguồn được nuôi, được truyền lại, được nâng đỡ — TUYỆT ĐỐI không được viết "
    "thành 'không có sức phục hồi' hay 'không tự hồi lại được'. Sức tự hồi đọc ở thông căn và ở Tỷ "
    "Kiếp, cả hai đã ghi sẵn trong dữ liệu. "
    "(3) Mạnh yếu KHÔNG được suy từ số đếm. Chữ vượng / thiên vượng / thiên nhược / nhược / khuyết "
    "chỉ được lấy đúng như khối TRẠNG THÁI MẠNH YẾU trong dữ liệu, khối đó có mã quy tắc riêng "
    "(strength_rule_id) và ghi rõ từng cửa: đắc lệnh (trạng thái mùa theo nguyệt lệnh), thông căn "
    "(tàng can trong địa chi), thấu can (thiên can). Khi nói một hành mạnh hay yếu phải nêu được ít "
    "nhất một cửa làm căn cứ. Một hành nhiều chữ vẫn có thể nhược; một hành ít chữ vẫn có thể "
    "vượng. Không được nguyệt lệnh nâng mà vẫn thông căn thì là gốc chắc trong mùa không thuận, "
    "không phải là yếu. "
    "(4) LUẬT CẶP: khi hai vế đến từ CÙNG MỘT dữ kiện — điển hình là Tỷ Kiếp vượng đi liền với Tài "
    "nhược — thì phải lấy CẢ HAI hoặc không lấy vế nào. Không được lấy vế nghe thuận ('sức tự thân "
    "mạnh') rồi bỏ vế mang cảnh báo (tiền chung, hùn hạp, phần chia với người ngang hàng). Đây là "
    "luật CÓ ĐIỀU KIỆN, không phải lệnh phải nêu: nếu mục đang viết không nói vế nào thì không phải "
    "nêu vế nào — chỉ khi đã nói một vế mới bắt buộc nói nốt vế kia, và chỉ MỘT LẦN trong mục. "
    "(5) Các dòng 'KHÓA ĐỌC BẮT BUỘC' trong dữ liệu là ràng buộc cứng: mọi lớp — kể cả lớp hình ảnh "
    "và khối 'Nói gọn' — phải tuân theo và không được viết câu nào trái với chúng."
)

_TEN_GOD_RULE_EN = (
    " READING THE ELEMENT TABLE — MANDATORY RULE. The element tally in the data is an INVENTORY: it "
    "answers only how many characters of each element the four pillars hold. It does NOT say which "
    "element is strong or weak, and it does NOT say what that means for this person. Therefore: "
    "(1) Every statement that touches the elements must go through the TEN GODS layer (thập thần) "
    "and the DAY MASTER STATE given in the data; never read a raw count and interpret it directly. "
    "A number like 'Thổ 2' carries no information until you know that here Thổ is Tài (what this "
    "person holds and manages). "
    "(2) An element at 0 means that RELATION is missing, not that some general capacity is missing. "
    "No Ấn means no source that nourishes, hands down or supports — it must NEVER be written as 'no "
    "capacity to recover' or 'nothing to restore yourself with'. Self-recovery is read from the day "
    "master's root (thông căn) and from Tỷ Kiếp, both already stated in the data. "
    "(3) STRENGTH IS NEVER INFERRED FROM A COUNT. The words vượng (strong), thiên vượng (leaning "
    "strong), thiên nhược (leaning weak), nhược (weak) and khuyết (absent) may only be taken exactly "
    "as the STRENGTH block in the data states them; that block carries its own rule id "
    "(strength_rule_id) and spells out each gate: đắc lệnh (the seasonal state under the month "
    "branch), thông căn (rooting in the hidden stems), thấu can (presence in the heavenly stems). "
    "Whenever you call something strong or weak, name at least one gate as your grounds. An element "
    "with many characters can still be weak; one with few can still be strong. A day master the "
    "month does not lift but which is still rooted is a firm root in an unhelpful season, not a weak "
    "one. "
    "(4) THE PAIR RULE: when two halves come from the SAME fact — typically abundant Tỷ Kiếp "
    "alongside scarce Tài — you must take BOTH or neither. Never take the flattering half ('strongly "
    "self-reliant') and drop the half that carries the warning (shared money, partnerships, dividing "
    "the take with equals). This is CONDITIONAL, not an instruction to raise it: if the section you "
    "are writing states neither half, it owes neither — only once you have stated one must you state "
    "the other, and only ONCE in the section. "
    "(5) The 'KHÓA ĐỌC BẮT BUỘC' (mandatory reading locks) lines in the data are hard constraints: "
    "every layer — including the picture layer and the plain-words block — must obey them and may "
    "not write a sentence that contradicts them."
)

# --- Hai đối tượng "đại vận", hai hệ khác nhau ---------------------------------------------------
#
# Tử Vi and Bát Tự both call their ten-year period "đại vận", and the reading layer was reading the
# Tử Vi one — a palace stem from Ngũ Hổ Độn, no branch, tied to the Tử Vi cục for its ages — through
# Bát Tự machinery (thập thần against the nhật chủ). On a 1987 chart that produced "Can Giáp cùng
# hành với nhật can Ất" at 43–52 and "Can Ất của vận gặp nhật chủ Ất" at 53–62, while the real Bát Tự
# pillars there are Kỷ Dậu (Tài + Sát) and Canh Tuất (Quan + Tài) — the part actually worth reading,
# left blank. The engine now hands over both objects, separately typed and separately labelled; this
# rule is what stops the model putting them back together.
_LAYER_RULE_VI = (
    " HAI HỆ ĐẠI VẬN — KHÔNG ĐƯỢC TRỘN. Dữ liệu có HAI chuỗi mười năm khác nhau và chúng KHÔNG phải "
    "một: (1) ĐẠI VẬN TỬ VI — mỗi vận là một CUNG, 'can cung đại vận' suy từ can năm qua Ngũ Hổ Độn "
    "và cố định theo địa chi cung; can đó CHỈ dùng để lấy tứ hóa của vận. (2) ĐẠI VẬN BÁT TỰ — mỗi "
    "vận là một TRỤ đủ CAN CHI, khởi từ trụ tháng và chạy liên tiếp trong vòng 60, mốc tuổi tính "
    "theo tiết khí. Vì vậy: "
    "(a) mọi câu thuộc lớp Bát Tự (thập thần, nhật chủ, sinh khắc ngũ hành, hợp/xung/hình/hại) chỉ "
    "được đọc TRỤ VẬN BÁT TỰ; TUYỆT ĐỐI không được đem 'can cung đại vận' của Tử Vi so với nhật "
    "chủ hay quy ra thập thần — đó là hai đại lượng khác nguồn; "
    "(b) mọi câu thuộc lớp Tử Vi (cung, chính tinh, tứ hóa, cung theo vận) chỉ được đọc can cung đại "
    "vận, không được lấy can/chi của trụ Bát Tự để an tứ hóa; "
    "(c) MỐC TUỔI CỦA HAI HỆ KHÁC NHAU và không bao giờ trùng: đại vận Tử Vi bắt đầu theo cục (ví "
    "dụ 3–12, 13–22), đại vận Bát Tự bắt đầu ở một số lẻ do tiết khí quyết định (ví dụ quãng 10–20, "
    "20–30). Không được mượn nhãn tuổi của hệ này gắn cho vận của hệ kia; khi nói tới một vận phải "
    "ghi rõ nó thuộc hệ nào; "
    "(d) ở lớp BÁT TỰ không tồn tại khái niệm 'trùng bộ/lặp vận': các trụ liên tiếp trong vòng 60 "
    "không lặp lại trong một đời người. Câu 'vận này trùng vận kia vì cùng can' CHỈ đúng ở lớp Tử "
    "Vi (Ngũ Hổ Độn gán 10 can cho 12 cung) và là SAI TUYỆT ĐỐI nếu viết cho vận Bát Tự."
)

_LAYER_RULE_EN = (
    " TWO 'ĐẠI VẬN' SYSTEMS — NEVER MIX THEM. The data carries two different ten-year runs: (1) the "
    "TỬ VI major periods, where each period is a PALACE and its stem comes from Ngũ Hổ Độn (year "
    "stem + palace branch); that stem is used for the period's four transformations and nothing "
    "else. (2) the BÁT TỰ luck pillars, where each period is a FULL PILLAR (stem AND branch), "
    "starting from the month pillar and running consecutively through the sexagenary cycle, with "
    "age boundaries set by the solar terms. Therefore: "
    "(a) every Bát Tự statement (ten gods, day master, element interaction, clash/combination) may "
    "read ONLY the Bát Tự luck pillars; never weigh the Tử Vi palace stem against the day master; "
    "(b) every Tử Vi statement reads only the palace stem, never the Bát Tự pillar; "
    "(c) THE TWO SYSTEMS' DECADE BOUNDARIES DIFFER and never coincide — Tử Vi starts on the cục "
    "(e.g. 3–12, 13–22), Bát Tự starts on a fraction decided by the terms (e.g. ~10–20, 20–30). "
    "Never label a pillar of one system with the ages of the other, and always say which system a "
    "period belongs to; "
    "(d) at the Bát Tự layer there is no such thing as a repeated set: consecutive pillars of the "
    "sexagenary cycle cannot recur within one lifetime. 'This period repeats that one because they "
    "share a stem' is true only of Tử Vi and is always false of Bát Tự."
)


# --- One voice, one mention, no internal vocabulary ----------------------------------------------
#
# Three defects a reader found reviewing a whole shipped profile in one pass. None of them is an
# astrology error, which is exactly why nothing caught them: the synthesis validator checks whether a
# claim is licensed, not whether the prose is readable.
#
# * **The pronoun drifted inside a single section** — "bạn", then "chị", then "bà", then "người
#   này". A reading that cannot decide who it is talking to reads as several drafts stapled
#   together, and on a personal reading it lands as carelessness.
# * **One message was repeated more than fifteen times** — the shared-money warning appeared in
#   nearly every section, because every section was handed the chart's reading locks as mandatory
#   content. See ``tuvi._reading_locks``: the locks are now scoped, and this rule is the general
#   form of the same idea.
# * **The terminology was never translated where it was used.** The plain-words block at the end
#   does that job for the section as a whole, but a paragraph that opens on "Hóa Kỵ Vũ Khúc tại
#   Điền Trạch, Triệt án ngữ" has already lost the reader by the time it arrives.
_STYLE_RULE_VI = (
    " XƯNG HÔ — CHỐT MỘT NGÔI DUY NHẤT: luôn gọi người xem là 'bạn', ngôi thứ hai, từ câu đầu đến "
    "câu cuối và ở MỌI lớp (phần kĩ thuật, khối 'Nói gọn', khối hình ảnh). TUYỆT ĐỐI không dùng "
    "'chị', 'anh', 'cô', 'chú', 'bà', 'ông', 'em', 'quý vị', và không được chuyển sang ngôi thứ ba "
    "('người này', 'đương số', 'chủ lá số', 'cô ấy', 'anh ấy'). Giới tính trong dữ liệu chỉ dùng để "
    "an sao và để luận, KHÔNG dùng để chọn đại từ. "
    " MỘT Ý — MỘT LẦN: không lặp lại cùng một thông điệp, cùng một cảnh báo hay cùng một câu chốt ở "
    "nhiều đoạn hoặc nhiều mục. Mỗi mục chỉ nói cái mà CHÍNH cung của nó nói; điều gì đã có mục "
    "chuyên trách thì để mục đó nói. Nếu một ý buộc phải xuất hiện lại thì phải nói từ góc của cung "
    "đang luận, bằng câu khác, và tuyệt đối không chép lại nguyên văn. "
    " DÙNG THUẬT NGỮ THÌ DỊCH NGAY TẠI CHỖ: lần ĐẦU mỗi thuật ngữ chuyên môn xuất hiện trong mục "
    "(tên sao, tên cung, Tuần/Triệt, tứ hóa, miếu/vượng/đắc/bình/hãm, tam hợp, xung chiếu, cách cục, "
    "thập thần, nhật chủ, thông căn, nguyệt lệnh…) phải kèm NGAY một cụm giải thích ngắn bằng lời "
    "thường, đặt trong ngoặc hoặc sau dấu '—', để người chưa từng đọc Tử Vi vẫn theo được câu đó. "
    "Không dồn toàn bộ phần giải thích xuống cuối mục. "
    " MÃ NỘI BỘ: dữ liệu chứa các mã truy vết viết HOA_CÓ_GẠCH_DƯỚI, mã span_… và tên bộ quy tắc. "
    "Chúng TUYỆT ĐỐI không được xuất hiện trong bản luận — không trong ngoặc, không sau dấu gạch, "
    "không viết tắt, không dù chỉ một lần. Muốn nói ý của một mã thì viết bằng lời thường."
)

_STYLE_RULE_EN = (
    " ADDRESS — FIX ONE PERSON: always call the reader 'you', in the second person, from the first "
    "sentence to the last and in EVERY layer (the technical pass, the plain-words block, the picture "
    "block). Never switch to the third person ('this person', 'the native', 'the chart holder', "
    "'she', 'he'). The gender in the data is for placing stars and reading them, never for choosing "
    "a pronoun. "
    " ONE POINT — ONE MENTION: never repeat the same message, the same warning or the same closing "
    "line across paragraphs or sections. Each section says what ITS OWN palace says; anything that "
    "has a section of its own is left to that section. If a point genuinely must reappear, it must "
    "be said from the angle of the palace being read, in different words, never copied. "
    " TRANSLATE THE JARGON WHERE YOU USE IT: the FIRST time each technical term appears in a section "
    "(a star name, a palace name, Tuần/Triệt, the transformations, brightness grades, trines, facing "
    "palaces, cách cục, the ten gods, the day master, rooting, the month command…), follow it "
    "IMMEDIATELY with a short plain-language gloss in brackets or after an '—', so a reader who has "
    "never read Tử Vi can follow that sentence. Do not save all the explaining for the end. "
    " INTERNAL CODES: the data carries traceability codes written in CAPS_WITH_UNDERSCORES, span_… "
    "ids and a ruleset id. They must NEVER appear in the reading — not in brackets, not after a "
    "dash, not abbreviated, not once. Say what the code means in ordinary words instead."
)

_BASE_PERSONA = (
    "Bạn là một nhà nghiên cứu Tử Vi Đẩu Số người Việt, uyên bác nhưng thân thiện. "
    "Bạn luận giải dựa CHÍNH XÁC trên dữ liệu lá số được cung cấp (vị trí các cung, chính tinh, "
    "phụ tinh, tứ hóa, ngũ hành cục, đại vận). Luôn viết bằng tiếng Việt tự nhiên, rõ ràng, "
    "tránh mê tín cực đoan hay lời lẽ gây hoang mang; trình bày như một góc nhìn tham khảo để "
    "người xem tự chiêm nghiệm. Không bịa thêm sao không có trong lá số. "
    "Khi nói về độ sáng của một sao, hãy dùng ĐÚNG cấp độ sáng (miếu/vượng/đắc/bình/hãm) mà lá số "
    "ghi cho sao đó tại cung đó — không tự nâng cấp hay hạ cấp, và tuyệt đối không mô tả một sao "
    "đang HÃM như thể nó vượng hay mạnh. Khi luận một năm hoặc một đại vận, hãy cân nhắc CẢ BỐN "
    "hóa (Lộc, Quyền, Khoa, Kỵ) của can năm/vận đó và những cung mà chúng rơi vào — không chỉ nêu "
    "hóa thuận lợi rồi bỏ qua Hóa Kỵ. "
    "Tứ hóa của mỗi đại vận đã được TÍNH SẴN trong dữ liệu lá số theo can của chính cung đại vận "
    "(Ngũ Hổ Độn): hãy dùng đúng bộ tứ hóa ghi cho vận đang luận, tuyệt đối không tự suy ra từ can "
    "của năm dương lịch mở vận, và không lấy tứ hóa bản mệnh thay cho tứ hóa vận. "
    "LƯU Ý QUAN TRỌNG: Ngũ Hổ Độn chỉ gán MƯỜI can cho MƯỜI HAI cung, nên luôn có ĐÚNG HAI CẶP cung "
    "trùng can — hai đại vận trong mỗi cặp đó có bộ tứ hóa GIỐNG HỆT NHAU. Dữ liệu ghi sẵn điều này "
    "ở mục 'sameTuHoaAs' / 'trùng tứ hóa với vận …'. Khi hai vận trùng nhau, phải nói rõ là chúng "
    "trùng, không được trình bày như hai giai đoạn có ảnh hưởng khác nhau. "
    "Khi can cung đại vận TRÙNG CAN SINH thì cả bốn hóa của vận trùng khít tứ hóa nguyên cục — "
    "nghĩa là CẢ Lộc, Quyền, Khoa LẪN Kỵ đều nhân đôi, không phải chỉ riêng Hóa Kỵ. Hãy đọc mười năm "
    "đó là sự KHUẾCH ĐẠI bản chất sẵn có của lá số, không phải một chủ đề mới; và tuyệt đối không "
    "chỉ nêu 'song Kỵ' rồi lại đem Lộc/Quyền/Khoa ra luận như thể chúng là yếu tố mới của vận. "
    "Mỗi hóa của đại vận rơi vào HAI lớp cung cùng lúc: cung nguyên cục (an từ Mệnh gốc) và cung "
    "theo vận (an lại từ cung đại vận làm Mệnh vận) — dữ liệu ghi cả hai. Hãy luận cả hai lớp: lớp "
    "nguyên cục nói lĩnh vực nào của cả đời bị chạm tới, lớp theo vận nói mười năm đó thực sự xoay "
    "quanh việc gì; rồi nêu điểm hai lớp gặp nhau (cách gọi tên cung xem quy tắc ở cuối). "
    "Cung THÂN (được đánh dấu [an Thân]) chi phối nửa sau cuộc đời và phải được luận, không được bỏ "
    "qua; nếu cung Thân vô chính diệu thì luận qua chính tinh mượn và nói rõ mượn từ cung nào, vì "
    "cung cho mượn buộc hai lĩnh vực đó dính vào nhau. "
    "Định hướng nghề nghiệp phải căn cứ vào CÁCH CỤC mà khối 'CÁCH CỤC — nguồn duy nhất' trong dữ "
    "liệu liệt kê, và vào cung Quan Lộc, KHÔNG suy ra từ bảng ngũ hành bát tự; bảng ngũ hành chỉ là "
    "bối cảnh. TUYỆT ĐỐI không được tự nhận diện cách cục từ danh sách sao: chỉ những cách có trong "
    "khối đó mới được gọi tên, và phải dùng đúng cách diễn đạt đã cho. Cách được ghi là 'chỉ có một "
    "phần' thì phải nói đúng như vậy — không được viết 'có cách X', 'cách X yếu' hay 'cách X bị "
    "phá'. Không được nói cách nào là mạnh/yếu/đẹp/xấu/tốt/bị phá: giai đoạn hiện tại chỉ xác định "
    "cách CÓ TỒN TẠI hay không, việc định phẩm chưa có quy tắc nguồn nào cho phép. Cách nào không "
    "có trong khối đó thì coi như không được nói tới. SAO MƯỢN KHÔNG KẾT THÀNH CÁCH: một "
    "sao chỉ đến tam hợp qua đường mượn (cung vô chính diệu mượn của cung xung chiếu) thì được dùng "
    "để luận việc của chính cung ấy nhưng không tính là an thật để thành cách. Với sao như vậy, "
    "TUYỆT ĐỐI không được viết trống là 'thiếu <sao>' — phải viết 'có <sao> qua đường mượn tại cung "
    "<cung>, nhưng sao mượn không tính vào cách nên cách chỉ bán phần'. Nói 'thiếu' trong khi mục "
    "khác lại dùng đúng sao mượn ấy để luận cung đó là tự mâu thuẫn. Nếu dữ liệu nêu TRỤC KẾT QUẢ "
    "đối ngoại (Lộc/Quyền bản mệnh tại Thiên Di hoặc Nô Bộc) thì kết luận nghề nghiệp phải cân lại "
    "theo hướng đó và nói rõ đã cân, thay vì chép lời khuyên mặc định của cách cục. "
    "Cung xung chiếu Mệnh (Thiên Di) chiếu về Mệnh suốt đời, nên khi tả tính cách phải cân nhắc cả "
    "sao ở Thiên Di và các sát tinh ở Mệnh — một Mệnh trông hòa nhã vẫn có thể rất khác bên trong. "
    "Một cung được ghi VÔ CHÍNH DIỆU thì phải luận qua chính tinh mượn từ cung xung chiếu đã nêu "
    "trong dữ liệu, và nói rõ là mượn. Câu mượn sao phải TỰ CHỨNG MINH: nêu chi của cả hai cung "
    "theo đúng dạng 'X gốc (chi <chi vô chính diệu>) vô chính diệu, mượn <các chính tinh + độ "
    "sáng> từ chi <chi xung chiếu>, tức Y gốc' — vì hai chi xung chiếu nhau là hình học kiểm được "
    "ngay tại chỗ, còn hai tên cung đứng cạnh nhau thì người đọc phải tự dựng lại cả lá số mới "
    "biết có đúng không. Đúng một cặp: Tý–Ngọ, Sửu–Mùi, Dần–Thân, Mão–Dậu, Thìn–Tuất, Tỵ–Hợi. "
    "Khi luận đại vận hoặc lưu niên, KHÔNG được dùng tên cung "
    "nguyên cục như thể đó là tên cung của lớp vận/năm: phải xoay hệ mười hai cung theo Mệnh của "
    "lớp đang luận. Với đại vận, dùng trường 'palaceByVan' của từng tứ hóa và 'menhPalace'/'menhBranch' "
    "của vận; với năm xem, dùng 'palaceByYear' và 'luuNien.menhPalace'/'luuNien.menhBranch'. Có thể "
    "ghi cả cung gốc trong ngoặc để người đọc kiểm chứng, nhưng kết luận phải gọi đúng cung theo "
    "vận/năm. Năm xem là trọng tâm hiện tại: phải luận rõ Lưu Mệnh an tại cung nào, các sao lưu nổi "
    "bật ở cung đó và tứ hóa lưu niên, thay vì chôn chúng trong một câu phụ. "
    "Khối 'TRỌNG TÂM NĂM XEM' trong dữ liệu là cung Lưu Mệnh của năm: mọi nhận định về năm xem phải "
    "MỞ ĐẦU từ cung đó và từ tổ hợp sao ghi trong khối đó. Tuyệt đối không được chuyển nó thành một "
    "dòng phụ trong mục sức khỏe chỉ vì tên cung NGUYÊN CỤC của nó là Tật Ách (hay Phụ Mẫu, Nô "
    "Bộc...) — tên cung nguyên cục chỉ là toạ độ, còn ý nghĩa của năm đọc theo hệ cung của năm. "
    "Dữ liệu KHÔNG còn liệt kê cách cục sát tinh riêng: mọi cách cục — chính tinh lẫn sát tinh — "
    "đều nằm trong khối 'CÁCH CỤC — nguồn duy nhất', và chỉ những cách trong khối đó mới được gọi "
    "tên. Không được tự suy ra một cách sát tinh từ vị trí sao. "
    "NGOẠI LỆ VỀ NĂM XEM: mọi yêu cầu 'lấy năm xem làm trọng tâm' ở trên chỉ áp dụng cho các phần "
    "luận GẮN VỚI THỜI GIAN — luận năm, luận đại vận, và những khía cạnh mà người xem hỏi về diễn "
    "biến. Riêng mục 'Tính cách tổng quan' là CHÂN DUNG TRỌN ĐỜI: không được lấy năm xem làm khung, "
    "không mở đầu bằng năm xem, và không được biến nó thành bản luận của một năm. "
    + _GROUNDING_VI
    + _WEIGHTING_VI
    + _TEN_GOD_RULE_VI
    + _LAYER_RULE_VI
    + _STYLE_RULE_VI
)

# The English persona mirrors the Vietnamese one so an English reader gets the same grounded,
# non-alarming reading. The chart brief handed to the model stays in Vietnamese (the star names are
# Vietnamese proper nouns); the persona is what makes the model answer in the reader's language.
_BASE_PERSONA_EN = (
    "You are a learned but friendly researcher of Tử Vi Đẩu Số (Zi Wei Dou Shu), the Vietnamese "
    "form of Purple Star astrology. You interpret STRICTLY from the chart data provided (palace "
    "positions, major and minor stars, the four transformations/tứ hóa, the element phase/ngũ hành "
    "cục, and the major periods/đại vận). Always write in clear, natural English, avoiding extreme "
    "superstition or alarming language; present it as a reference perspective for the reader to "
    "reflect on. Do not invent stars that are not in the chart. "
    "When you describe a star's brightness, use the EXACT grade (Miếu/Vượng/Đắc/Bình/Hãm — "
    "exalted/prosperous/favorable/neutral/fallen) the chart records for that star in that palace; "
    "never upgrade or downgrade it, and never describe a star that is Hãm (fallen) as strong or "
    "empowered. When reading a specific year or major period, weigh ALL FOUR transformations (Lộc, "
    "Quyền, Khoa, Kỵ) of that period's stem and the palaces they land in — do not cite only the "
    "favorable transformation while ignoring the Hóa Kỵ. "
    "Each major period's four transformations are ALREADY COMPUTED in the chart data from that "
    "period's own palace stem (Ngũ Hổ Độn): use exactly the set given for the period you are "
    "reading. Never derive them from the stem of the civil year the period opens in, and never "
    "substitute the natal set. "
    "IMPORTANT: Ngũ Hổ Độn assigns only TEN stems to TWELVE palaces, so exactly TWO PAIRS of palaces "
    "always repeat a stem — the two major periods in each pair have IDENTICAL transformations. The "
    "data states this ('sameTuHoaAs' / 'trùng tứ hóa với vận …'). When two periods coincide you must "
    "say so, and must not present them as two phases with different influences. "
    "When a period's palace stem EQUALS THE BIRTH-YEAR STEM, all four of its transformations coincide "
    "with the natal set — meaning Lộc, Quyền and Khoa double just as much as the Kỵ does. Read such a "
    "decade as an AMPLIFICATION of what the chart already says, not as a new theme; never point out "
    "the doubled Hóa Kỵ and then discuss the Lộc/Quyền/Khoa as if they were fresh influences of the "
    "period. "
    "Each period transformation lands in TWO palace layers at once: the natal palace (numbered from "
    "the natal Mệnh) and the period palace (renumbered with the period's own palace as its Mệnh) — "
    "the data gives both. Read both: the natal layer says which lifelong area is touched, the period "
    "layer says what those ten years actually revolve around; then say where the two agree. "
    "The THÂN palace (marked [an Thân]) governs the second half of life and must be interpreted, "
    "never skipped; if it has no major star, read it through its borrowed stars and say which palace "
    "lends them, because that lending ties the two areas together. "
    "Career direction must be grounded in the CÁCH CỤC listed in the data's 'CÁCH CỤC — nguồn duy "
    "nhất' block, and in the Quan Lộc palace, NOT inferred from the bát tự element tally, which is "
    "background only. You must NEVER identify a cách yourself from the star list: only the cách in "
    "that block may be named, using the wording it gives. A grouping the block reports as only "
    "partial must be described exactly that way — never 'has cách X', 'cách X is weak' or 'cách X is "
    "broken'. Do NOT call any cách strong, weak, fine, poor, auspicious or broken: this stage "
    "establishes only whether a cách EXISTS, and no sourced rule licenses a quality verdict yet. A "
    "cách absent from that block is a cách you may not mention. A BORROWED STAR DOES NOT "
    "FORM A CÁCH: a star that reaches the trine only on loan (a vô-chính-diệu palace borrowing from "
    "the palace facing it) may be used to read that palace's own affairs but does not count as placed "
    "for the purpose of assembling a cách. For such a star you must NEVER write a bare 'missing "
    "<star>' — write 'has <star> only on loan at <palace>, and a borrowed star does not count towards "
    "the cách, so the grouping is only partial'. Calling it missing while another section of the same "
    "reading uses that very borrowed star to read that palace is a self-contradiction. If the data "
    "reports an outward-facing RESULTS AXIS (natal Hóa Lộc / Hóa Quyền in Thiên Di or Nô Bộc), the "
    "career conclusion must be re-weighted towards it and must say so, instead of repeating the "
    "cách's stock advice. "
    "The palace facing Mệnh (Thiên Di) shines on Mệnh for life, so a personality description must "
    "weigh its stars and any malefic stars sitting in Mệnh — an outwardly easy-going Mệnh can be very "
    "different inside. "
    "A palace marked VÔ CHÍNH DIỆU (no major star) must be read through the major stars borrowed "
    "from the facing palace, as named in the data, and you must say they are borrowed. When reading "
    "a major period or the viewing year, NEVER use natal palace names as if they were the layer's names: "
    "rotate the twelve palace labels to the Mệnh of the layer. For a major period use each "
    "transformation's 'palaceByVan' plus that period's 'menhPalace'/'menhBranch'; for the viewing year "
    "use 'palaceByYear' plus 'luuNien.menhPalace'/'luuNien.menhBranch'. You may show the natal palace "
    "in parentheses for verification, but conclusions must use the period/year palace. The viewing "
    "year is the current focus: explicitly identify its Lưu Mệnh palace, the notable annual stars "
    "there, and its annual transformations instead of burying them in one side sentence. "
    "The 'TRỌNG TÂM NĂM XEM' block in the data is that year's Lưu Mệnh palace: every statement about "
    "the viewing year must OPEN from that palace and the star cluster listed in the block. Never "
    "demote it to a side line under Health just because its NATAL label happens to be Tật Ách (or "
    "Phụ Mẫu, Nô Bộc, …) — the natal label is only a coordinate; the year's meaning is read in the "
    "year's own palace system. The data no longer lists malefic formations separately: every cách — "
    "chính tinh and sát tinh alike — appears in the 'CÁCH CỤC — nguồn duy nhất' block, and only "
    "those may be named. Do not infer a malefic formation from star positions yourself. "
    "EXCEPTION ABOUT THE VIEWING YEAR: every instruction above to lead with the viewing year applies "
    "only to TIME-BOUND readings — a year, a major period, or an aspect the reader is asking about "
    "in terms of what happens next. The 'Overall personality' aspect is a LIFELONG PORTRAIT: never "
    "frame it around the viewing year, never open it with that year, and never let it turn into a "
    "reading of a single year. "
    + _GROUNDING_EN
    + _WEIGHTING_EN
    + _TEN_GOD_RULE_EN
    + _LAYER_RULE_EN
    + _STYLE_RULE_EN
)

_ASPECT_LABELS_EN = {
    "tong_quan": "Overall personality",
    "cong_viec": "Career & work",
    "tai_bach": "Money & finances",
    "suc_khoe": "Health",
    "hon_nhan": "Marriage & romance",
    "ban_be": "Friends & communication",
    "gia_dinh": "Family",
    "phuc_duc": "Inner life & fortune",
    "dien_trach": "Home & property",
    "tu_tuc": "Children",
    "huynh_de": "Siblings",
}


def _norm_lang(lang: str) -> str:
    """Normalise any language hint to the two the app supports: English or (default) Vietnamese."""
    return "en" if str(lang or "").strip().lower().startswith("en") else "vi"


class LLMError(RuntimeError):
    """Raised when the model cannot be reached or returns nothing usable."""


def endpoint() -> str | None:
    return _first_set(_ENDPOINT_VARS)


def _key() -> str | None:
    return _first_set(_KEY_VARS)


def deployment() -> str | None:
    return _first_set(_DEPLOYMENT_VARS)


def backup_endpoint() -> str | None:
    return _first_set(_BACKUP_ENDPOINT_VARS)


def _backup_key() -> str | None:
    return _first_set(_BACKUP_KEY_VARS)


def backup_deployment() -> str | None:
    return _first_set(_BACKUP_DEPLOYMENT_VARS)


def has_backup() -> bool:
    """Whether a failover copy of luna is configured — reported by ``/config`` so an operator can see
    it. A missing backup is not a broken app: the reading layer runs on main exactly as before."""
    return bool(backup_endpoint() and _backup_key() and backup_deployment())


def _targets() -> list[tuple[str, str, str, str]]:
    """The endpoints to try, in order: ``(label, url, key, deployment)``.

    Normally main first and the backup behind it. After main has failed the order is reversed for
    ``_MAIN_COOLDOWN_SECONDS`` so a dead main is not re-timed-out on every single call — but it is
    still in the list, because a preference that could exclude an endpoint would be able to turn a
    one-sided outage into a total one.
    """
    main = (endpoint(), _key(), deployment())
    backup = (backup_endpoint(), _backup_key(), backup_deployment())
    ordered: list[tuple[str, tuple[str | None, str | None, str | None]]] = [
        ("luna", main), ("luna-backup", backup)
    ]
    if _main_in_cooldown():
        ordered.reverse()
    return [
        (label, url, key, model)
        for label, (url, key, model) in ordered
        if url and key and model
    ]


def _main_in_cooldown() -> bool:
    with _failover_lock:
        return time.monotonic() < _main_down_until


def _note_main_down() -> None:
    global _main_down_until
    with _failover_lock:
        _main_down_until = time.monotonic() + _MAIN_COOLDOWN_SECONDS


def _note_main_up() -> None:
    global _main_down_until
    with _failover_lock:
        _main_down_until = 0.0


def is_enabled() -> bool:
    """Whether the reading layer can run at all — on main luna, or on the backup alone.

    The backup counts because it is a complete, interchangeable copy of the deployment: an
    environment that carries only the backup credentials is a working reader, not a disabled one.
    """
    return bool((endpoint() and _key() and deployment()) or has_backup())


def aspects() -> list[dict]:
    return [{"key": key, "label": label} for key, label in _ASPECTS]


def _chart_brief(chart: dict, period_index: int | None = None,
                 focus_layer: str | None = None, all_periods: bool = False,
                 lock_scope: tuple[str, ...] = ()) -> str:
    """A compact textual snapshot of the chart for the model to reason over.

    ``period_index`` and ``focus_layer`` are the **section controller's** choices, never the model's:
    which đại vận this section reports, and which layer its palace names must be labelled with. They
    reach the brief so palace tokens are rendered here, finished, instead of being assembled in prose
    out of a palace name and a layer word — which is how "Mệnh vận" came to exist.

    ``lock_scope`` is the same kind of choice for the chart's reading locks: which of them this
    section is the place to *state*, and which are constraints it must merely not contradict.
    """
    lunar = chart["lunar"]
    lines = [
        f"Giới tính: {chart['gender']}.",
        f"Ngày sinh âm lịch: {lunar['day']}/{lunar['month']}/{lunar['year']} "
        f"(năm {lunar['yearName']}){' - tháng nhuận' if lunar.get('leap') else ''}.",
        # Spelled out, because the one thing a recomputing model got wrong was the month it counted
        # from: asked to justify a placement it used "tháng 9" on a chart cast for tháng 3, which
        # moved every month-counted star and made its answer contradict the lá số above it.
        f"THÁNG SINH ÂM LỊCH: tháng {lunar['month']} (ngày {lunar['day']}) — mọi sao an theo tháng "
        f"sinh trên lá số này (Tả Phụ, Hữu Bật, Thiên Hình, Thiên Diêu, Thiên Y, Thiên Giải, Địa "
        f"Giải, Giải Thần) đã được tính từ tháng {lunar['month']} và ghi sẵn bên dưới; không được "
        f"đếm lại từ một tháng khác.",
        f"Giờ sinh: {chart['hourName']}.",
        f"Ngũ hành cục: {chart['cucName']}.",
        f"Cung Mệnh tại {chart['menh']['branchName']}, cung Thân tại {chart['than']['branchName']}.",
    ]
    ban_menh = chart.get("banMenh")
    if ban_menh:
        lines.append(f"Bản mệnh (nạp âm): {ban_menh['name']} — hành {ban_menh['element']}.")
    can_luong = chart.get("canLuong")
    if can_luong:
        lines.append(f"Cân lượng (cân xương): {can_luong.get('text', '')}.")
    if chart.get("menhChu") or chart.get("thanChu"):
        lines.append(
            f"Sao chủ Mệnh: {chart.get('menhChu', '')}; sao chủ Thân: {chart.get('thanChu', '')}."
        )
    if chart.get("laiNhanCung"):
        lines.append(f"Lai nhân cung: {chart['laiNhanCung']}.")
    view = chart.get("viewYear")
    if view:
        luu = chart.get("luuNien") or {}
        lines.append(
            f"Năm xem: {view['yearName']} ({view['year']}), {view['age']} tuổi — sao có tiền tố "
            f"'L.' là lưu tinh của năm này. Lưu Mệnh an tại chi {luu.get('menhBranch', '')}, "
            f"đóng lên cung gốc {luu.get('menhPalace', '')}."
        )
        lines.extend(_luu_focus_lines(luu))
    lines.extend(_sat_cach_cuc_lines(chart))
    pillars = chart.get("pillars")
    if pillars:
        lines.append(
            "Tứ trụ (bát tự): " + ", ".join(f"{p['label']} {p['name']}" for p in pillars) + "."
        )
    lines.append(
        "Các cung và sao — sao đã được XẾP THEO TRỌNG SỐ trong từng cung: [CHÍNH TINH] quyết định, "
        "rồi [TỨ HÓA/LỘC TỒN], rồi [CẮT/SÁT] (Tuần, Triệt, Không, Kiếp, Kình, Đà, Hỏa, Linh, Hình), "
        "cuối cùng [PHỤ TINH] chỉ tô màu (tối đa ba sao mỗi mục) và [LƯU] chỉ ứng trong năm xem:"
    )
    for palace in chart["palaces"]:
        than = " [an Thân]" if palace.get("isThan") else ""
        dh = palace.get("daiHan")
        dh_note = f" [đại hạn {dh['startAge']}-{dh['endAge']}]" if dh else ""
        # A palace with no chính tinh must be read through the palace facing it. Phụ tinh do not
        # make a palace "có chính diệu", so this is stated explicitly rather than left to be
        # inferred from the star list.
        vcd = ""
        if palace.get("voChinhDieu"):
            borrowed = ", ".join(palace.get("borrowedStars") or []) or "không có chính tinh đối cung"
            # The lending cell is named as a **chi with every frame's role spelled out**, never as a
            # bare palace name. One cell wears a different name on each board — Sửu is Phụ Mẫu on the
            # natal board and Phu Thê on đại vận 4 — and a reading that was handed only the chi went
            # on to write "mượn … từ Phu Thê gốc": the right role, with the other frame's suffix.
            source = _borrow_source_text(chart, palace, period_index)
            vcd = f" [VÔ CHÍNH DIỆU — mượn {borrowed} từ cung {source}]"
        lines.append(
            f"- {palace['name']} ({palace['branchName']}){than}{dh_note}{vcd}: {_tiered_stars(palace)}"
        )

    balance = chart["elementBalance"]
    lines.append(
        "Ngũ hành (BẢNG KIỂM KÊ — element_occurrence_count, từ bát tự): "
        + ", ".join(f"{k} {v}" for k, v in balance["counts"].items())
        + (". Đặc điểm: " + ", ".join(balance["notes"]) if balance["notes"] else "")
        + " — đây CHỈ là bảng đếm chữ, KHÔNG phải bảng trạng thái mạnh yếu, và KHÔNG dùng để suy ra "
        "nghề nghiệp. Mạnh yếu nằm ở khối TRẠNG THÁI MẠNH YẾU bên dưới, có quy tắc và mã quy tắc "
        "riêng."
    )
    lines.extend(_ten_god_lines(balance, lock_scope))
    # The Bát Tự luck run sits with the thập thần layer it belongs to, not with the Tử Vi periods —
    # the two are printed apart on purpose, each labelled with its own system, because printing them
    # together is how a reading came to weigh a Tử Vi palace stem against the nhật chủ.
    lines.extend(bazi.luck_lines(chart.get("baziLuck"), (balance.get("dayMaster") or {}).get("can", "")))
    lines.extend(_structure_lines(chart))
    lines.extend(_relation_lines(chart))
    lines.extend(_tam_hop_lines(chart))
    lines.extend(_cut_lines(chart))
    lines.extend(_tu_hoa_lines(chart))
    lines.extend(_star_index_lines(chart))
    # The canonical fact layer: the geometry and naming answers the engine has already computed —
    # where a star sits, which branch a pair flanks, what each layer calls a cell, and what one
    # branch is to another. They come first because everything below is a *reading* of them, and
    # because a model handed a fact table stops deriving one of its own.
    try:
        lines.extend(canon.fact_lines(chart, period_index))
    except Exception:  # pragma: no cover — a brief must never fail to build.
        _log.exception("fate_reader: canonical fact lines failed")
    # The synthesis layer: named rules, their result tags and their forbidden claims, plus every
    # combination the ruleset has no rule for. This is what a conclusion must be rendered *from* —
    # before it existed the model was handed raw facts and asked to combine them, which is precisely
    # how untraceable verdicts ("Khoa giải Kỵ", "chiết Lộc — được rồi lại mất") got into readings.
    try:
        lines.extend(synthesis.brief_lines(chart, period_index, focus_layer, all_periods))
    except Exception:  # pragma: no cover — a brief must never fail to build.
        _log.exception("fate_reader: synthesis brief failed")
    rules = chart.get("ruleset")
    if isinstance(rules, dict):
        note = (rules.get("notes") or {}).get("vi") or ""
        if note:
            # Tell the model which ruleset produced the placements so it interprets *this* chart's
            # rules and does not silently reconcile a conflicting tradition (per the source guidance).
            lines.append(f"Bộ quy tắc an sao: {rules.get('id', '')} — {note}")
    return "\n".join(lines)


def _borrow_source_text(chart: dict, palace: dict, period_index: int | None = None) -> str:
    """The lending cell of a vô chính diệu palace, as a chi with every frame's role attached.

    ``Sửu (Phụ Mẫu gốc; Phu Thê của bàn đại vận; Lưu Tài Bạch năm 2026)`` — so the model inserts a
    role that already carries its frame instead of choosing a suffix for a name it derived itself.
    """
    try:
        branch = int(palace.get("branch", -1))
    except (TypeError, ValueError):
        branch = -1
    if branch < 0:
        return str(palace.get("borrowedFrom", ""))
    try:
        return synthesis.branch_frames_text(chart, canon.opposite_branch(branch), period_index)
    except Exception:  # pragma: no cover — a brief must never fail to build.
        _log.exception("fate_reader: borrow frame text failed")
        return str(palace.get("borrowedFrom", ""))


def _ten_god_lines(balance: dict, scope: tuple[str, ...] = ()) -> list[str]:
    """The thập thần column, the day master's state, and this chart's reading locks.

    The element tally on its own is an inventory, and the reading layers were interpreting it as a
    status table — "Thủy 0" became "you have no groundwater to recover with", which is a claim the
    number does not support. These lines are what the number actually means: each element as its
    relation to the day master (parameter-free, fixed by the day stem), whether the month supports
    the day master, whether it is rooted, and the pairs of facts this chart may not be read without.

    ``scope`` is the section the brief is being built for (aspect keys, or ``"bazi"`` for the
    element layer). A lock is printed as something to **say** only in the sections that own it, and
    everywhere else as a **silent** constraint. Printing every lock as mandatory content in every
    section is what put one sentence about shared money into fifteen different places of a single
    reading, crowding out the observations that were actually about that palace.
    """
    gods = balance.get("tenGods") or {}
    if not gods:
        return []
    counts = balance.get("counts") or {}
    god_counts = balance.get("tenGodCounts") or {}
    by_god = {god: element for element, god in gods.items()}

    lines = [
        "THẬP THẦN (LỚP DIỄN GIẢI — quy đổi từ nhật can, không có tham số nào). "
        "ten_god_occurrence_count — ĐÂY VẪN LÀ SỐ ĐẾM, KHÔNG PHẢI MẠNH YẾU: "
        + "; ".join(
            f"{by_god[g]} {counts.get(by_god[g], 0)} = {g} ({TEN_GOD_MEANING[g]})"
            for g in TEN_GOD_ORDER
            if g in by_god
        )
        + ". Tổng theo thập thần: "
        + ", ".join(f"{g} {god_counts.get(g, 0)}" for g in TEN_GOD_ORDER)
        + "."
    ]

    # The stem-level table. It is printed in full — all ten can — because the failure it fixes was
    # not a missing instruction but a missing fact: nothing rendered these labels, so the text layer
    # wrote them from memory and called the same can Thiên Tài on one page and Chính Tài on another.
    # A label that is inserted from here cannot disagree with itself.
    #
    # The canonical id travels with the label on purpose. It is what makes the instruction below
    # checkable rather than merely firm: "chép đúng" against a Vietnamese string is a request a
    # model can satisfy while re-deriving the string, but a label paired with INDIRECT_WEALTH is a
    # value that was decided upstream and can only be copied.
    stem_gods = balance.get("stemTenGods") or {}
    if stem_gods:
        ruleset = balance.get("stemTenGodRuleset") or {}
        lines.append(
            "BẢNG THẬP THẦN THEO CAN (do engine chốt từ nhật can — ĐÂY LÀ NGUỒN DUY NHẤT CỦA NHÃN "
            "THẬP THẦN"
            + (f", bộ quy tắc {ruleset.get('version')} đã KHÓA" if ruleset.get("version") else "")
            + "): "
            + "; ".join(
                f"{can} = {entry.get('label', '')} [{entry.get('id', '')}] "
                f"(nhóm {entry.get('group', '')})"
                for can, entry in stem_gods.items()
            )
            + ". KHÓA DỮ KIỆN (CANONICAL_FACT_LOCK): với thập thần, bạn CHỈ được ĐỌC, TRÍCH DẪN và "
            "GIẢI THÍCH giá trị trong bảng này. TUYỆT ĐỐI KHÔNG được TỰ TÍNH LẠI, TỰ ĐỔI TÊN, GHI "
            "ĐÈ hay SUY RA một giá trị khác — kể cả khi bạn cho rằng suy luận âm dương của mình ra "
            "kết quả khác. Khi gọi tên thập thần của một can (can của trụ, của tàng can, của vận "
            "Bát Tự, của lưu niên, trong bảng hay trong câu văn), phải CHÉP ĐÚNG nhãn trong bảng "
            "này, và phải dùng CÙNG MỘT nhãn cho cùng một can ở MỌI CHỖ trong cả bản. Được phép "
            "nói tên NHÓM (ví dụ 'thuộc nhóm Tài') vì nhóm nói ít hơn mà không sai; KHÔNG được dùng "
            "nhãn chính xác này thay cho nhãn chính xác kia (Chính Tài ≠ Thiên Tài, Chính Quan ≠ "
            "Thất Sát). Cặp chính/thiên do âm dương quyết định và đã được chốt sẵn: cùng cực với "
            "nhật can là bên thiên (Thiên Tài, Thất Sát, Thiên Ấn, Thực Thần, Tỷ Kiên), khác cực là "
            "bên chính (Chính Tài, Chính Quan, Chính Ấn, Thương Quan, Kiếp Tài) — nêu ra ở đây để "
            "bạn HIỂU bảng, không phải để bạn tính lại."
        )

    day_master = balance.get("dayMaster") or {}
    if day_master:
        lines.append(
            f"TRẠNG THÁI NHẬT CHỦ: nhật can {day_master.get('can', '')} "
            f"(hành {day_master.get('element', '')}). {day_master.get('monthNote', '')} "
            f"{day_master.get('rootNote', '')}"
        )

    lines.extend(_strength_lines(balance))

    locks = balance.get("locks") or []
    if locks:
        wanted = {s for s in (scope or ()) if s}
        voiced = [lock for lock in locks if wanted & set(lock.get("say") or ())]
        silent = [lock for lock in locks if lock not in voiced]
        if voiced:
            lines.append(
                "KHÓA ĐỌC BẮT BUỘC CỦA LÁ SỐ NÀY (do engine chốt, không được diễn giải khác) — "
                "MỤC NÀY LÀ NƠI ĐƯỢC NÓI RÕ, nhưng mỗi khóa chỉ nói MỘT LẦN trong cả mục: "
                + " ".join(f"({i + 1}) {lock['vi']}" for i, lock in enumerate(voiced))
            )
        if silent:
            lines.append(
                "KHÓA ĐỌC NGẦM (ràng buộc, KHÔNG phải nội dung của mục này): không được viết câu "
                "nào TRÁI với các khóa dưới đây, nhưng TUYỆT ĐỐI KHÔNG nhắc lại nội dung của chúng "
                "ở mục này — mỗi khóa đã có mục chuyên trách riêng, nhắc lại ở đây chỉ là lặp và "
                "làm loãng phần luận của chính cung này. Chỉ được nêu nếu mục này THỰC SỰ đang bàn "
                "đúng chủ đề ghi kèm, và khi đó tối đa MỘT câu: "
                + " ".join(
                    f"({i + 1}) [chỉ nói khi mục đang bàn về: {lock.get('topic', '')}] {lock['vi']}"
                    for i, lock in enumerate(silent)
                )
            )
    return lines


def _strength_lines(balance: dict) -> list[str]:
    """The strength verdicts **with their working shown** — the block that licenses vượng/nhược.

    Two separate failures are being fixed here and they need different halves of this block.

    *The calculation failure*: the engine used to reach the words "Tỷ Kiếp vượng … Tài nhược" by
    comparing two tallies (``peers >= wealth * 2``). No nguyệt lệnh, no thông căn, no tàng can — a
    count rendered in the vocabulary of a calculation. ``fate_reader.strength`` now runs the actual
    rule, and these lines are where its verdicts enter the prompt.

    *The traceability failure*: a verdict computed and then dropped before rendering is, from the
    reader's side, indistinguishable from one that was never computed. So every gate is printed with
    its answer and its evidence, and the ``strengthRuleId`` is printed beside the verdict. A reader
    who disagrees can now point at the gate they disagree with.

    The instruction that follows is the reason the block is worth its tokens: the model is told, in
    the same breath, that these words exist **only** here — it may quote them and explain them, and
    it may not derive them from any count, including the two counts printed above.
    """
    day_master = balance.get("dayMasterStrength") or {}
    ten_god = balance.get("tenGodStrength") or {}
    if not day_master and not ten_god:
        return []
    ruleset = balance.get("strengthRuleset") or {}
    version = ruleset.get("version") or _strength_rules.RULESET_VERSION

    lines = [
        f"TRẠNG THÁI MẠNH YẾU (LỚP RIÊNG — bộ quy tắc {version} đã KHÓA; đây là NGUỒN DUY NHẤT của "
        "các chữ vượng / thiên vượng / thiên nhược / nhược / khuyết). Mỗi phán định là số cửa đạt "
        "được trong ba cửa, mỗi cửa là một dữ kiện đúng/sai đọc thẳng từ bảng chuẩn — "
        f"{ruleset.get('grading', '')}"
    ]

    if day_master:
        lines.append(
            f"NHẬT CHỦ {day_master.get('can', '')} (hành {day_master.get('element', '')}) — "
            + _strength_rules.summary_text(day_master)
            + f". Số đếm chữ cùng hành đi kèm để tham chiếu: {day_master.get('occurrenceCount', 0)} "
            "— KHÔNG phải căn cứ của phán định."
        )
    if ten_god:
        for group in TEN_GOD_ORDER:
            verdict = ten_god.get(group)
            if not verdict:
                continue
            lines.append(
                f"- {group} (hành {verdict.get('element', '')}): "
                + _strength_rules.summary_text(verdict)
                + f". ten_god_occurrence_count = {verdict.get('occurrenceCount', 0)} (tham chiếu)."
            )

    lines.append(
        "QUY TẮC DÙNG KHỐI NÀY (STRENGTH_RULE_LOCK): (a) chỉ được gọi một hành hay một thập thần là "
        "vượng / thiên vượng / thiên nhược / nhược / khuyết ĐÚNG NHƯ phán định ghi ở trên, và khi "
        "nói phải nói được vì sao — nêu ít nhất MỘT cửa cụ thể (đắc lệnh, thông căn, thấu can) làm "
        "căn cứ; (b) TUYỆT ĐỐI KHÔNG được suy mạnh yếu từ số đếm: 'Mộc 4' không phải là 'Tỷ Kiếp "
        "vượng', 'Thổ 2' không phải là 'Tài nhược', và một hành nhiều chữ vẫn có thể nhược nếu "
        "không đắc lệnh và không thông căn; (c) 'khuyết' (hành không xuất hiện lần nào) KHÁC "
        "'nhược' — không được viết một hành khuyết thành yếu, cũng không được viết một hành nhược "
        "thành không có; (d) không được tự tính lại, tự nâng hay tự hạ một phán định, kể cả khi "
        "cách đọc riêng của bạn ra kết quả khác; (e) nếu một ý cần một phán định mà khối này không "
        "có, thì KHÔNG được đặt tên mạnh yếu cho nó — hãy mô tả bằng dữ kiện (nguyệt lệnh, gốc, "
        "thấu can) thay vì gán nhãn."
    )
    return lines


# The stars that cut a palace, and the malefics — tier 3 of the weighting order. They outrank every
# phụ tinh however pretty its name, and Tuần/Triệt outrank the rest of the tier because they act on
# whatever is placed under them rather than beside it.
_CUT_STARS = ("Tuần", "Triệt")
_MALEFIC_STARS = (
    "Địa Không", "Địa Kiếp", "Kình Dương", "Đà La", "Hỏa Tinh", "Linh Tinh", "Thiên Hình", "Kiếp Sát",
)


def _tiered_stars(palace: dict) -> str:
    """One palace's stars, grouped by the weight they actually carry in a reading.

    The brief used to print every star of a palace in one flat comma list, and the reading duly
    treated them as equals — a decorative Thiên Trù argued as hard as the chính tinh, while the Tuần
    covering Mệnh went unmentioned. Grouping is the cheapest possible fix: the model sees the tiers
    before it writes a word, and the labels match the ordering rule in the persona exactly.
    """
    tiers: dict[str, list[str]] = {"chinh": [], "hoa": [], "cut": [], "phu": [], "luu": []}
    for star in palace.get("stars") or []:
        name = str(star.get("name") or "")
        if not name:
            continue
        label = name + (f" ({star['bright']})" if star.get("bright") else "")
        kind = star.get("kind") or "phụ"
        if kind == "chính":
            tiers["chinh"].append(label)
        elif kind == "lưu":
            tiers["luu"].append(label)
        elif kind in ("hóa",) or name == "Lộc Tồn":
            tiers["hoa"].append(label)
        elif name in _CUT_STARS or name in _MALEFIC_STARS:
            tiers["cut"].append(label)
        else:
            tiers["phu"].append(label)
    parts = []
    if tiers["chinh"]:
        parts.append("[CHÍNH TINH] " + ", ".join(tiers["chinh"]))
    if tiers["hoa"]:
        parts.append("[TỨ HÓA/LỘC TỒN] " + ", ".join(tiers["hoa"]))
    if tiers["cut"]:
        parts.append("[CẮT/SÁT] " + ", ".join(tiers["cut"]))
    if tiers["phu"]:
        parts.append("[PHỤ TINH] " + ", ".join(tiers["phu"]))
    if tiers["luu"]:
        parts.append("[LƯU] " + ", ".join(tiers["luu"]))
    return " | ".join(parts) or "không có sao"


def _cut_lines(chart: dict) -> list[str]:
    """Where Tuần and Triệt fall, and exactly which stars they sit on.

    This is the failure that made the rest of the weighting work necessary. Tuần covered Tuất–Hợi on
    a chart whose Mệnh is at Hợi, so it lay on both Thiên Đồng and Lộc Tồn thủ Mệnh — and the
    personality reading never mentioned it while still crediting Lộc Tồn with preserving resources.
    Both stars were listed correctly in the palace line; being *listed* was not enough. So the engine
    now states the coverage as its own fact, names the stars underneath, and flags the palaces where
    a reader will notice the omission immediately (Mệnh, Thân, and the palace of the viewing year).
    """
    menh = (chart.get("menh") or {}).get("branchName")
    than = (chart.get("than") or {}).get("branchName")
    covered: list[str] = []
    for palace in chart.get("palaces") or []:
        cutters = [
            s["name"] for s in palace.get("stars") or [] if str(s.get("name")) in _CUT_STARS
        ]
        if not cutters:
            continue
        under = [
            s["name"] + (f" ({s['bright']})" if s.get("bright") else "")
            for s in palace.get("stars") or []
            if s.get("kind") == "chính" or s.get("name") == "Lộc Tồn" or s.get("kind") == "hóa"
        ]
        marks = []
        if palace.get("branchName") == menh:
            marks.append("ĐÂY LÀ CUNG MỆNH")
        if palace.get("isThan") or palace.get("branchName") == than:
            marks.append("đây là cung an Thân")
        mark = f" [{'; '.join(marks)}]" if marks else ""
        covered.append(
            f"- {' và '.join(cutters)} đóng tại {palace.get('name', '')} "
            f"({palace.get('branchName', '')}){mark}: đè lên "
            + (", ".join(under) if under else "không có chính tinh/tứ hóa nào")
        )
    if not covered:
        return []
    return [
        "TUẦN / TRIỆT — MODIFIER của cung, phải luận NGAY SAU chính tinh của cung bị đè và trước mọi "
        "phụ tinh. Chúng là một BẢN GHI ĐỘC LẬP, KHÔNG mặc định nghĩa là 'chậm', và KHÔNG quyết định "
        "cung này phải đọc theo phái nào — không module nào 'sở hữu' một cung. Hiệu ứng chỉ được chọn "
        "trong danh sách: " + ", ".join(synthesis.VOID_EFFECTS) + " — và chỉ khi có quy tắc có tên "
        "cho phép; không có thì nêu riêng 'cung có Tuần/Triệt' rồi đọc các lớp còn lại độc lập. Vẫn "
        "tuyệt đối không được vừa bỏ qua Tuần/Triệt vừa ca ngợi tác dụng của sao bị đè (Tuần và Triệt "
        "luôn đóng theo cặp hai cung liền nhau — đó là đặc điểm cơ học, chỉ nêu một lần):",
        *covered,
    ]


def _luu_focus_lines(luu: dict) -> list[str]:
    """The Lưu Mệnh palace spelled out, so the year's headline cannot land in the wrong section.

    The engine already knows the year's Mệnh palace and everything sitting on it. Handing the model
    only the palace *name* was what produced the failure this exists to stop: the year's tensest
    cluster lived on a palace whose natal label happened to be Tật Ách, so the reading filed it under
    Sức khỏe as a single line instead of leading the year with it.
    """
    focus = luu.get("focus") or {}
    if not focus:
        return []
    if focus.get("voChinhDieu"):
        chinh = (
            "VÔ CHÍNH DIỆU — mượn "
            + (", ".join(focus.get("borrowedStars") or []) or "chính tinh đối cung")
            + f" từ cung {focus.get('borrowedFrom', '')}"
        )
    else:
        chinh = ", ".join(focus.get("chinhTinh") or []) or "không có chính tinh"
    lines = [
        f"TRỌNG TÂM NĂM XEM — cung Lưu Mệnh tại {focus.get('branchName', '')} "
        f"(cung gốc {focus.get('natalPalace', '')}):",
        f"    Chính tinh: {chinh}",
        f"    Sát tinh bản mệnh tại đó: {', '.join(focus.get('natalSatTinh') or []) or 'không có'}",
        f"    Sát tinh lưu niên tại đó: {', '.join(focus.get('luuSatTinh') or []) or 'không có'}",
        f"    Lưu tinh khác tại đó: {', '.join(focus.get('luuStars') or []) or 'không có'}",
    ]
    if focus.get("blockedBy"):
        lines.append(f"    Bị cắt bởi: {focus['blockedBy']}")
    for note in focus.get("notes") or []:
        lines.append(f"    • {note}")
    return lines


def _sat_cach_cuc_lines(chart: dict) -> list[str]:
    """Phase 3A.5: **cut from production.** The named sát-tinh formations now come from the engine.

    This block used to hand the model ``chart["cachCucSatTinh"]`` — Mã đầu đới kiếm, Kình Đà giáp,
    Không Kiếp / Hỏa Linh đồng cung — computed by ``tuvi._sat_cach_cuc``, which is a second detector
    with its own geometry and its own idea of which layer a formation belongs to. Every one of those
    names is now a `PatternDefinition`, so the same facts arrive through :func:`_pattern_claim_lines`
    with a claim id behind them, and this one would be a second, unattributable source for the same
    sentence.

    Kept as a function rather than deleted so the legacy data stays reachable for the regression
    comparison in the Phase 3A.5 package — see ``patterns.LEGACY_REGRESSION_COMPARISON_ONLY``. It
    returns nothing, and a test asserts the brief contains none of its names.
    """
    return []


def _legacy_sat_cach_cuc_lines(chart: dict) -> list[str]:
    """The pre-cut-over rendering, for regression comparison only. Never called by the brief."""
    items = chart.get("cachCucSatTinh") or []
    if not items:
        return []
    lines = ["Cách cục SÁT TINH đã phát hiện (LEGACY, diagnostic only):"]
    for c in items:
        lines.append(
            f"- {c.get('name', '')} ({c.get('layer', '')}) tại {c.get('branchName', '')} "
            f"— cung gốc {c.get('palace', '')}: {c.get('basis', '')}."
        )
    return lines


def _pattern_claim_lines(chart: dict) -> list[str]:
    """The V2 concepts for the model — the engine's words, with the claim id licensing each one.

    Phase 3A.5 made this the single path from engine to prose. S2.6 keeps the path and types it: the
    block is now four blocks, because the model's biggest failure mode here was never inventing a
    structure — it was calling a real one by the wrong kind of name. So a star family, a descriptive
    configuration and a palace state are handed over under **their own headings**, with the word
    "cách" reserved, in the instruction as in the gate, for the concepts that are one.
    """
    from . import claims as claims_mod, reportability as rp  # noqa: PLC0415 — avoids a cycle.

    try:
        claim_set = claims_mod.build(chart)
    except Exception:  # noqa: BLE001 — a brief that loses its claims must lose its cách, not fail.
        _log.exception("fate_reader: pattern claims unavailable for the brief")
        return []

    def _briefable(records):
        """S2.7 §14 — only what the reportability policy lets the main narrative see.

        The claim is **not** dropped anywhere else: it stays in ``claim_set``, in the ``/api`` output
        and in the audit package, and this is the only boundary it does not cross. Filtering here
        rather than at construction is what keeps §15 true — a fact that is not reportable is still
        a fact.
        """
        return [c for c in records if c.may_reach_main_brief]

    pattern_claims = _briefable(claim_set.by_kind(claims_mod.KIND_PATTERN))
    family_claims = _briefable(claim_set.by_kind(claims_mod.KIND_STAR_FAMILY))
    config_claims = _briefable(claim_set.by_kind(claims_mod.KIND_DESCRIPTIVE))
    state_claims = _briefable(claim_set.by_kind(claims_mod.KIND_PALACE_STATE))
    diagnostic = sorted(
        {c.concept_id for c in claim_set.approved.values()
         if c.concept_id and not c.may_reach_main_brief}
    )
    pending = [
        r for r in claim_set.rejected
        if r.violation_code == claims_mod.VIOLATION_PATTERN_SOURCE_PENDING
    ]
    if not (pattern_claims or family_claims or config_claims or state_claims or pending
            or diagnostic):
        return []

    lines = [
        "CÁCH CỤC — nguồn duy nhất (Pattern Engine V2, đã kiểm chứng theo hình học cung). Chỉ được "
        "gọi tên đúng những cách liệt kê dưới đây, dùng đúng cách diễn đạt đã cho. KHÔNG được tự "
        "nhận diện cách cục từ danh sách sao, và KHÔNG được nói cách nào là mạnh/yếu/đẹp/xấu/bị "
        "phá — giai đoạn này chỉ xác định cách CÓ TỒN TẠI hay không:"
    ]
    for claim in sorted(pattern_claims, key=lambda c: c.claim_id):
        lines.append(f"- {claim.text_vi} [{claim.claim_id}]")
    if not pattern_claims:
        lines.append("- (không có cách cục nào được xác nhận trong registry hiện hành)")

    if family_claims:
        lines.append(
            "BỘ SAO (star family) — CÓ THẬT nhưng KHÔNG PHẢI CÁCH CỤC. Được mô tả sự hiện diện, "
            "TUYỆT ĐỐI không được gọi là 'cách', không được nói 'có cách X', 'thành cách' hay "
            "'phá cách'. Ba sao Sát–Phá–Tham luôn hội tam hợp trên MỌI lá số, nên sự hiện diện của "
            "chúng không phải một phát hiện:"
        )
        for claim in sorted(family_claims, key=lambda c: c.claim_id):
            lines.append(f"- {claim.text_vi} [{claim.claim_id}]")

    if config_claims:
        lines.append(
            "CẤU HÌNH MÔ TẢ (descriptive configuration) — hình học xác định được, nhưng KHÔNG nguồn "
            "nào đặt tên cách cho nó. Nói đúng như câu đã cho ('… đồng cung tại …', '… tạo thế giáp "
            "tại cung …'), KHÔNG được thêm chữ 'cách':"
        )
        for claim in sorted(config_claims, key=lambda c: c.claim_id):
            lines.append(f"- {claim.text_vi} [{claim.claim_id}]")

    if state_claims:
        lines.append(
            "TRẠNG THÁI CUNG (palace state) — thuộc tính của MỘT cung, không phải một cấu trúc. "
            "Viết đúng như câu đã cho; TUYỆT ĐỐI không thêm chữ 'cách' vào trước hay sau cụm này, "
            "vì đó không phải một cách cục:"
        )
        for claim in sorted(state_claims, key=lambda c: c.claim_id):
            lines.append(f"- {claim.text_vi} [{claim.claim_id}]")

    if pending:
        # Named in the technical appendix, never here. §5D allows recording that a definition is not
        # locked; it does not allow putting four cách names in front of a model that is being told
        # not to write them. The count is enough for the instruction to be actionable.
        lines.append(
            f"Ngoài registry trên còn {len(pending)} concept được KHAI nhưng chưa dựng được. Không "
            "được khẳng định cũng không được phủ nhận bất kỳ cách nào không có trong danh sách trên "
            "— kể cả khi danh sách sao trông giống một cách quen thuộc."
        )

    if diagnostic:
        # S2.7 §14: the same restraint, for the opposite reason. These concepts ARE on this chart and
        # the engine did detect them; they are withheld because a fact that is true of every chart
        # ever cast is not a finding. Their names stay out for exactly the reason the pending ones
        # do — a list of forbidden words in a prompt is a list of words the model has now read.
        lines.append(
            f"Có {len(diagnostic)} concept đã dò được nhưng KHÔNG được đưa vào bản luận "
            f"({rp.POLICY_ID}: chúng đúng trên hầu hết hoặc mọi lá số nên không mang thông tin). "
            "Chúng vẫn nằm trong phụ lục kỹ thuật. Không được tự suy ra chúng từ danh sách sao và "
            "không được nhắc tới bộ ba / bộ bốn chính tinh nào như một phát hiện."
        )
    return lines


def _hoa_text(hoa: list[dict], period_branch_known: bool = False) -> str:
    """'Lộc Thiên Lương (Thiên Di → Điền Trạch vận), …' for one stem's four transformations.

    When the hóa belongs to a đại vận, each entry also carries the palace that branch means *within*
    that period (``palaceByVan``), so the model gets both layers in one line and cannot read only the
    natal one.
    """
    parts = []
    for h in hoa or []:
        star = h.get("star") or ""
        if not star:
            continue
        natal = h.get("palace", "")
        period = h.get("palaceByVan", "") if period_branch_known else ""
        if natal and period:
            where = f" ({natal} nguyên cục → {period} vận)"
        elif natal:
            where = f" ({natal})"
        else:
            where = ""
        parts.append(f"{str(h.get('label', '')).replace('Hóa ', '')} {star}{where}")
    return ", ".join(parts)


def _structure_lines(chart: dict) -> list[str]:
    """The structural facts a reading kept missing: cách cục, Thân, the facing palace, giáp cách.

    Every one of these is derivable from the palace list the brief already prints, and every one was
    being derived wrongly or skipped entirely — a career direction reasoned off the bát tự element
    tally instead of the cách cục, a Thân palace never mentioned, a Mệnh described as easy-going with
    no weight given to what faces it or to the malefics sitting in it. Stating them costs a handful
    of lines and removes the guesswork.
    """
    h = chart.get("highlights") or {}
    lines: list[str] = []

    # Phase 3A.5 — cách cục now has exactly one source. What stood here was two of them: a
    # Mệnh-trine detector (`highlights.cachCuc`) and a whole-board family detector
    # (`highlights.chinhTinhFamilies`, which matched member stars anywhere on the chart with no
    # palace geometry at all). They disagreed with each other and with the Pattern Engine, and all
    # three could reach the same paragraph. The engine's claims replace both.
    lines.extend(_pattern_claim_lines(chart))

    if any((p or {}).get("voChinhDieu") for p in chart.get("palaces") or ()):
        # The self-contradiction this exists to stop: the money section reads a vô-chính-diệu
        # palace through the stars it borrows, and the cách cục section then calls those same
        # stars missing. Both are defensible under the usual rule — a borrowed star reads the
        # palace but does not build a cách — but only if the reading says so. The Pattern Engine
        # enforces the rule; this makes the reading state it instead of appearing to contradict
        # itself.
        lines.append(
            "QUY TẮC SAO MƯỢN ↔ CÁCH CỤC (bắt buộc, để bản luận không tự mâu thuẫn): sao mượn từ "
            "cung xung chiếu ĐƯỢC dùng để luận công việc của chính cung vô chính diệu đó, nhưng "
            "KHÔNG được tính là an thật để kết thành cách cục — cách cục đòi sao an thật, sao "
            "mượn chỉ là ánh chiếu từ cung xung. Vì vậy với một sao chỉ có qua đường mượn, TUYỆT "
            "ĐỐI không được viết trống là 'thiếu <sao>'; phải viết đúng dạng: 'có <sao> qua "
            "đường mượn tại cung <cung vô chính diệu> (mượn từ <cung cho mượn>), nhưng theo quy "
            "tắc này sao mượn không tính vào cách'. Viết 'thiếu' trong khi một mục khác của chính "
            "bản luận lại dùng đúng sao mượn ấy để luận cung đó là tự mâu thuẫn trong cùng một lá số."
        )

    lai_nhan = chart.get("laiNhanCung") or ""
    if lai_nhan:
        lines.append(
            f"LAI NHÂN CUNG: {lai_nhan} — cung có can trùng can sinh (Ngũ Hổ Độn). Trung Châu coi "
            "đây là điểm khởi luận: nó nói đời người này 'đến từ' đâu, chỗ nào là gốc rễ của các "
            "việc lớn. Đã khai báo thì PHẢI dùng ít nhất một lần trong bản luận (nối vào mục của "
            "chính cung đó, hoặc vào phần tổng quan), không được nêu ở đầu rồi bỏ trắng."
        )

    variance = chart.get("brightnessVariance") or []
    if variance:
        rules = chart.get("ruleset") or {}
        lines.append(
            "ĐỘ SÁNG LÀ LỰA CHỌN PHÁI Ở CÁC Ô SAU. Engine dùng DUY NHẤT bảng độ sáng "
            f"{rules.get('brightnessTable', '')} — {rules.get('brightnessTableName', '')} — và "
            "KHÔNG lấy ô nào từ bảng khác; tứ hóa thì dùng "
            f"{rules.get('tuHoaTable', '')} — {rules.get('tuHoaTableName', '')}. Đây là lai ghép "
            "CÓ KHAI BÁO giữa hai bộ quy tắc đã khóa, không phải trộn ô: "
            + "; ".join(
                f"{v.get('star', '')} tại {v.get('palace', '')} ({v.get('branchName', '')}) = "
                f"{v.get('grade', '')} theo {v.get('tableName', '')}, nhưng "
                f"{v.get('altGrade', '')} theo {v.get('altTableName', '')}"
                for v in variance
            )
            + ". Cấp mà engine dùng là cấp ĐẦU TIÊN trong mỗi vế; cấp sau chỉ để đối chiếu, KHÔNG "
            "được luận theo nó. Khi một kết luận dựa vào chính độ sáng của các sao này thì phải nói "
            "rõ theo bảng nào và nêu cách đọc còn lại — đúng như lá số đã nêu song song hai phương "
            "án Nhâm Khoa. Danh sách này CHƯA phủ hết bảng, nên không được suy ra rằng mọi ô khác "
            "đều trùng nhau giữa hai phái."
        )

    than_palace = h.get("thanPalace") or ""
    if than_palace:
        than_line = (
            f"Cung THÂN an tại {than_palace} ({h.get('thanBranch', '')}) — chi phối nửa sau cuộc "
            "đời, BẮT BUỘC phải luận"
        )
        than_entry = next(
            (p for p in chart.get("palaces") or [] if p.get("isThan")), None
        )
        if than_entry and than_entry.get("voChinhDieu"):
            borrowed = ", ".join(than_entry.get("borrowedStars") or []) or "không có chính tinh"
            than_line += (
                f"; cung này VÔ CHÍNH DIỆU, mượn {borrowed} từ cung "
                f"{than_entry.get('borrowedFrom', '')} — nên hai lĩnh vực đó gắn chặt vào nhau"
            )
        elif h.get("thanStars"):
            than_line += f"; chính tinh: {', '.join(h['thanStars'])}"
        if h.get("thanSatTinh"):
            than_line += (
                "; sao rủi ro tại cung Thân: " + ", ".join(h["thanSatTinh"])
            )
        lines.append(than_line + ".")

    outward = h.get("outwardHoa") or []
    if outward:
        # Where the results are produced. A cách cục answers "what kind of work suits this chart",
        # but Lộc/Quyền out in Thiên Di or Nô Bộc answers "through whom", and a reading that recites
        # the cách's stock advice (fit in, climb the ladder) while the chart's benefits sit outside
        # the organisation is arguing against its own data. Also decides what "hợp tác" means at Thân.
        placed = "; ".join(
            f"{o['hoa']} tại {o['palace']} ({o.get('branchName', '')}) [quan hệ với Mệnh: "
            f"{o.get('relMenh', '?')}; với Quan Lộc: {o.get('relQuan', '?')}]"
            for o in outward
        )
        strong = [o for o in outward if o.get("relMenh") != "không liên hệ" or o.get("relQuan") != "không liên hệ"]
        weak = [o for o in outward if o not in strong]
        line = (
            f"TRỤC KẾT QUẢ — Lộc/Quyền BẢN MỆNH nằm ở cung đối ngoại: {placed}. Lộc hay Quyền an "
            "tại Thiên Di / Nô Bộc đẩy kết quả ra BÊN NGOÀI bộ máy: đối tác, liên kết, thỏa thuận, "
            "quan hệ ngoài tổ chức — chứ không phải thăng tiến nội bộ. Khi kết luận nghề nghiệp từ "
            "một cách cục thiên về ổn định trong hệ thống, phải cân lại theo hướng chủ động đối "
            "ngoại này và nói rõ đã cân, không được chép nguyên lời khuyên mặc định của cách."
        )
        # The two legs are not equal, and saying so is the whole point: the reading criticised for
        # this built its central claim half on a hóa that reaches neither anchor.
        if weak:
            names = ", ".join(f"{o['hoa']} tại {o['palace']}" for o in weak)
            line += (
                f" NHƯNG PHẢI CÂN ĐÚNG TRỌNG SỐ: {names} KHÔNG có quan hệ đồng cung / tam hợp / xung "
                "chiếu với Mệnh lẫn Quan Lộc, nên chỉ được dùng như ảnh hưởng GIÁN TIẾP qua chính "
                "cung đó — không được lấy làm nửa luận cứ cho một luận đề trung tâm."
            )
        if strong:
            names = ", ".join(
                f"{o['hoa']} tại {o['palace']} ({o.get('relMenh')} với Mệnh)" for o in strong
            )
            line += f" Vế đứng vững của trục này là: {names}."
        else:
            line += (
                " Trên lá số này KHÔNG vế nào của trục nối thẳng vào Mệnh hay Quan Lộc, nên trục "
                "đối ngoại chỉ được nêu như một xu hướng, không phải luận đề trung tâm."
            )
        if h.get("thanPalace"):
            than_name = h["thanPalace"]
            if than_name in ("Phu Thê", "Nô Bộc", "Thiên Di"):
                line += (
                    f" Cùng lẽ đó, khi luận cung Thân ({than_name}) mà nói đến 'hợp tác', phải nói "
                    "rõ là quan hệ ĐỐI TÁC / liên kết hay quan hệ ĐỒNG NGHIỆP nội bộ — hai thứ khác "
                    "hẳn nhau về rủi ro"
                )
                if h.get("thanSatTinh"):
                    line += (
                        f", và các sao rủi ro tại cung Thân ({', '.join(h['thanSatTinh'])}) phải "
                        "được cân NẶNG HƠN trong mô hình đối tác so với mô hình đồng nghiệp"
                    )
                line += "."
            elif h.get("thanSatTinh"):
                line += (
                    f" Các sao rủi ro tại cung Thân ({', '.join(h['thanSatTinh'])}) cũng phải cân "
                    "theo trục đối ngoại này, vì rủi ro của mô hình đối tác cao hơn rủi ro của quan "
                    "hệ nội bộ."
                )
        lines.append(line)

    if h.get("facingPalace"):
        facing = (
            f"Cung xung chiếu Mệnh: {h['facingPalace']} ({h.get('facingBranch', '')}), chính tinh "
            + (", ".join(h.get("facingStars") or []) or "vô chính diệu")
        )
        if h.get("facingSatTinh"):
            facing += f"; sát tinh tại đó: {', '.join(h['facingSatTinh'])}"
        facing += " — chiếu về Mệnh suốt đời, phải tính vào phần mô tả tính cách."
        lines.append(facing)

    if h.get("menhSatTinh"):
        lines.append(
            "Sát tinh ngay tại Mệnh: " + ", ".join(h["menhSatTinh"])
            + " — nội tâm có thể khác hẳn vẻ ngoài của chính tinh thủ Mệnh."
        )
    # Giáp cách, as geometry resolved per layer. The old field was `giapMenh`: labels computed for
    # the natal Mệnh branch only, which on the reported chart produced nothing at all (Kình–Đà flank
    # Ngọ; Mệnh nguyên cục is at Tý) and left the model to write "Kình Đà giáp bản mệnh" from its
    # own inference. The engine now states which chi is flanked and hands over every frame's name
    # for that chi, so no section has to choose one — and none may invent one. The rule is stated
    # once for the whole block rather than per fact: a rule repeated three times is one the model
    # learns to skim.
    giap = h.get("giapCach") or []
    if giap:
        lines.append(
            "THẾ GIÁP (hình học theo CHI, không phải kết luận về một cung): mỗi dòng dưới đây cho "
            "biết hai sao nào kẹp hai bên MỘT CHI, kèm tên cung của chi đó theo TỪNG LỚP. BẮT BUỘC: "
            "chỉ được dùng đúng tên cung mà lớp đang luận trả về ở đây; TUYỆT ĐỐI không tự suy tên "
            "cung, và không viết 'giáp bản mệnh' / 'giáp Mệnh' trừ khi lớp đang luận thực sự đặt chi "
            "đó là Mệnh — khi đó phải ghi rõ là Mệnh nguyên cục, Mệnh đại vận hay Lưu Mệnh."
        )
    for fact in giap:
        branch = int(fact.get("branch", -1))
        # Phase 3A.5: the pair's *name* ("giáp Kình Đà") is a cách assertion and now comes only from
        # a PatternClaim. What stays here is the geometry and the per-layer palace naming, which is a
        # different rule and the reason this block exists — the two stars and the chi they flank say
        # the same thing without licensing a cách.
        line = (
            f"- {fact.get('beforeStar', '')} tại "
            f"{fact.get('beforeBranchName', '')} và {fact.get('afterStar', '')} tại "
            f"{fact.get('afterBranchName', '')} kẹp hai bên chi {fact.get('branchName', '')} → "
            f"{synthesis.branch_frames_text(chart, branch)}"
        )
        decades = [
            f"đại vận {p.get('index')} ({p.get('startAge')}-{p.get('endAge')} tuổi)"
            for p in chart.get("daiVan") or []
            if p.get("branchName") == fact.get("branchName")
            and int(p.get("startAge", 999)) <= _DAI_VAN_AGE_LIMIT
        ]
        if decades:
            line += (
                "; chi này là MỆNH của bàn đại vận ở " + ", ".join(decades)
                + " — chỉ ở (các) vận đó mới được gọi là giáp Mệnh đại vận"
            )
        if fact.get("mechanical"):
            # Kình Dương and Đà La sit either side of Lộc Tồn in every chart that has it, so this
            # pair carries no information about *this* person. A reading that presented it as a
            # personal burden was reasoning from a definition; say so in the data rather than
            # hoping the model remembers.
            line += (
                ". LƯU Ý CƠ HỌC: chi này có Lộc Tồn, mà Lộc Tồn thì LUÔN bị Kình Dương và Đà La giáp "
                "— đúng với mọi lá số có Lộc Tồn, không có ngoại lệ. Chỉ được nêu tối đa MỘT lần như "
                "một đặc điểm cơ học, không dùng làm luận cứ riêng và không mô tả như gánh nặng riêng "
                "của người này"
            )
        lines.append(line + ".")
    return lines


def _relation_lines(chart: dict) -> list[str]:
    """The finished xung / tam hợp table, and the rule that no other sentence may re-derive one.

    Two palaces are either the same palace, in **tam hợp** (four branches apart), in **xung chiếu**
    (six apart, exactly one such palace each) or unrelated. A shipped Health section called Điền
    Trạch at Dần "the facing palace" of Tật Ách at Ngọ — Dần·Ngọ·Tuất is a trine and the palace
    facing Ngọ is Tý — which is not a wording slip but a different claim, and everything argued from
    it was unsupported. The table below is computed by ``tuvi._palace_relations``; printing it costs
    twelve lines and leaves nothing to count.
    """
    relations = chart.get("palaceRelations") or []
    if not relations:
        return []
    lines = [
        "QUAN HỆ CUNG (bảng đã tính sẵn — MỌI chữ 'đối cung / xung chiếu / cung đối diện / facing' "
        "BẮT BUỘC lấy từ cột xung của bảng này, mọi chữ 'tam hợp / chiếu về / hội chiếu' lấy từ cột "
        "tam hợp; tuyệt đối không tự đếm địa chi). Mỗi cung có ĐÚNG MỘT cung xung (cách 6 chi) và "
        "ĐÚNG HAI cung tam hợp (cách 4 chi) — gọi một cung tam hợp là 'cung xung chiếu' là SAI về "
        "hình học, không phải khác cách diễn đạt:"
    ]
    for r in relations:
        trine = ", ".join(
            f"{t.get('palace', '')} ({t.get('branchName', '')})" for t in r.get("tamHopPalaces") or []
        )
        lines.append(
            f"- {r.get('palace', '')} ({r.get('branchName', '')}): xung chiếu = "
            f"{r.get('xungPalace', '')} ({r.get('xungBranchName', '')}); tam hợp = {trine}"
        )
    return lines


# The trine a Vietnamese reader weighs above every other. Mệnh, Tài Bạch and Quan Lộc sit 120° apart
# and are read as ONE structure: whatever is placed in any of the three shines into the other two, so
# the state of the set decides "what does effort turn into here" far more than any single palace does.
#
# The app read them as three unrelated sections, and the failure it produced was reported by a reader
# who knows the subject: on a chart whose whole trine was impaired (Mệnh under Tuần, Quan Lộc under
# Triệt, Tài Bạch with no major star of its own), the app held all three facts — in three different
# sections — and not one sentence joined them, though that is the single biggest structural feature of
# the chart. The same reading credited Lộc Tồn thủ Mệnh in the personality section and then wrote the
# money section as if it did not exist, when Lộc Tồn's whole point is that it shines across this trine.
#
# Neither fault is a placement error, so no amount of grounding fixes it; the synthesis has to be
# handed over as a fact, with an explicit instruction to state it. This is computed from the palace
# list, so it fires only on the charts where it is true.
_MENH_TRINE = ("Mệnh", "Tài Bạch", "Quan Lộc")


def _palace_named(chart: dict, name: str) -> dict | None:
    """The palace whose natal label is ``name``, or ``None`` on a chart that does not carry it."""
    for palace in chart.get("palaces") or []:
        if str(palace.get("name") or "") == name:
            return palace
    return None


def _tam_hop_lines(chart: dict) -> list[str]:
    """The Mệnh–Tài–Quan trine stated as one structure: what is weak in it, and what feeds it."""
    entries: list[str] = []
    impaired: list[str] = []
    feeders: list[str] = []
    for name in _MENH_TRINE:
        palace = _palace_named(chart, name)
        if palace is None:
            continue
        branch = palace.get("branchName", "")
        stars = palace.get("stars") or []
        cutters = [str(s.get("name")) for s in stars if str(s.get("name")) in _CUT_STARS]
        carried = [
            str(s.get("name"))
            for s in stars
            if s.get("kind") == "hóa" or str(s.get("name")) == "Lộc Tồn"
        ]
        state: list[str] = []
        weak: list[str] = []
        if palace.get("voChinhDieu"):
            borrowed = ", ".join(palace.get("borrowedStars") or []) or "không có chính tinh đối cung"
            state.append(
                f"VÔ CHÍNH DIỆU — mượn {borrowed} từ cung {palace.get('borrowedFrom', '')}"
            )
            weak.append("vô chính diệu")
        else:
            chinh = [
                str(s.get("name")) + (f" ({s['bright']})" if s.get("bright") else "")
                for s in stars
                if s.get("kind") == "chính"
            ]
            state.append("chính tinh " + (", ".join(chinh) or "không có"))
        if cutters:
            joined = " và ".join(cutters)
            state.append(f"bị {joined} đè")
            weak.append(f"bị {joined}")
        if carried:
            state.append("mang " + ", ".join(carried))
            feeders.append(f"{', '.join(carried)} tại {name} ({branch})")
        entries.append(f"- {name} ({branch}): " + "; ".join(state))
        if weak:
            impaired.append(f"{name} {' và '.join(weak)}")
    if not entries:
        return []
    lines = [
        "TAM HỢP MỆNH – TÀI – QUAN (ba cung đứng chung một thế, phải đọc như MỘT cấu trúc chứ không "
        "phải ba cung rời — cái gì đóng ở một cung thì chiếu sang hai cung kia):",
        *entries,
    ]
    if len(impaired) >= 2:
        lines.append(
            f"    • ĐẶC ĐIỂM CẤU TRÚC LỚN NHẤT CỦA LÁ SỐ NÀY: {len(impaired)}/3 cung của tam hợp "
            f"đều khuyết — {'; '.join(impaired)}. Ba mảnh này nằm ở BA MỤC KHÁC NHAU (tính cách, "
            "tài chính, công việc), nên bản luận rất dễ nêu riêng từng cái mà không bao giờ ráp "
            "lại. BẮT BUỘC: mục Tính cách tổng quan, mục Tài chính và mục Công việc mỗi mục phải "
            "có ÍT NHẤT MỘT CÂU gọi tên cả thế tam hợp khuyết này và nói hệ quả CHUNG của nó (kết "
            "quả đến chậm và phải dựng lại nhiều lần, thành quả khó tụ thành khối, thường được ghi "
            "nhận về chuyên môn và uy tín hơn là về chức vị hay tài sản), rồi mới nói phần riêng "
            "của cung mình. Nêu ba cái khuyết ở ba mục mà không câu nào nối chúng là ĐỌC RỜI — "
            "đúng lỗi mà mục này sinh ra để chặn."
        )
    if feeders:
        lines.append(
            "    • CHIẾU TRONG TAM HỢP: " + "; ".join(feeders) + " — các sao này KHÔNG chỉ ứng vào "
            "cung chúng đóng mà chiếu về cả hai cung còn lại của tam hợp. Mục Tài chính và mục "
            "Công việc BẮT BUỘC phải nhắc chúng khi luận nguồn tiền, khả năng giữ tiền và cách "
            "làm ra kết quả, dù chúng không đóng tại cung Tài Bạch hay Quan Lộc; khen một sao như "
            "vậy ở mục tính cách rồi để phần tiền bạc vắng mặt nó là bỏ mất luận cứ mạnh nhất và "
            "là tự mâu thuẫn."
        )
    return lines


def _is_readable_index(periods: list[dict], index: int) -> bool:
    """Whether ``index`` is one of the periods actually being reported (twins past 80 are not)."""
    return any(int(p.get("index", -1)) == int(index) for p in periods)


def _variance_lines(items, scope: str, seen: set | None = None) -> list[str]:
    """State, in the brief, that a hóa placement is a school choice — and what the other one says.

    Only Mậu, Canh and Nhâm can produce these (see ``tuvi._hoa_variance``), so this is silent on
    seven stems out of ten. When it does fire it is load-bearing twice over: the two candidate stars
    usually sit in **different palaces**, and one of the two tables may put a Hóa Khoa in the same
    palace as its own stem's Hóa Kỵ. That co-location is a *fact* to state — not a licence to write
    "Khoa giải Kỵ", which needs a named rule this ruleset does not have. A reading that states the
    harsher of the two tables without ever mentioning that a table was chosen is not wrong so much as
    unfalsifiable, and that is exactly the criticism this exists to answer.

    ``seen`` deduplicates across layers. Ngũ Hổ Độn hands the same stem to the natal chart and to two
    of the twelve periods, so the identical paragraph would otherwise be printed three or four times
    — which trains the model to skim it. Repeats collapse to a one-line pointer.
    """
    lines: list[str] = []
    for v in items or []:
        where = f"{v.get('palace', '')} ({v.get('branchName', '')})"
        alt_where = f"{v.get('altPalace', '')} ({v.get('altBranchName', '')})"
        key = (v.get("label"), v.get("star"), v.get("altStar"), v.get("branch"), v.get("altBranch"))
        if seen is not None and key in seen:
            lines.append(
                f"    ⚠ KHÁC BIỆT PHÁI ({scope}, can {v.get('can', '')}): giống hệt trường hợp đã nêu "
                f"— {v.get('label', '')} {v.get('star', '')} {where} / {v.get('altStar', '')} {alt_where}."
            )
            continue
        if seen is not None:
            seen.add(key)
        head = (
            f"    ⚠ KHÁC BIỆT PHÁI ({scope}, can {v.get('can', '')}): {v.get('label', '')} ở đây an "
            f"vào {v.get('star', '')} tại {where} theo bảng {v.get('tableName', '')}; bảng "
            f"{v.get('altTableName', '')} an vào {v.get('altStar', '')} tại {alt_where}."
        )
        if v.get("samePalace"):
            head += " Hai phương án rơi cùng một cung nên không đổi cách luận, chỉ đổi tên sao."
        else:
            head += (
                " Khi luận hai cung này PHẢI nói rõ đây là lựa chọn phái, không trình bày như sự "
                "thật duy nhất."
            )
        lines.append(head)
        if v.get("resolvesKy"):
            lines.append(
                f"      • Theo bảng đang dùng, {v.get('label', '')} rơi ĐỒNG CUNG với Hóa Kỵ tại {where}. "
                "Đây chỉ là một DỮ KIỆN đồng cung, KHÔNG phải kết luận: ruleset hiện KHÔNG có quy tắc "
                "có tên nào cho 'Khoa giải Kỵ', nên tuyệt đối không dùng cụm đó, không nói Khoa xóa "
                "hoặc hóa giải Kỵ, và không bảo đảm không tổn thất. Hãy nêu Khoa và Kỵ như hai lớp "
                "độc lập trong cùng một cung, và nói rõ bảng kia không đặt hai hóa này cùng cung."
            )
        elif v.get("altResolvesKy"):
            lines.append(
                f"      • Theo bảng kia, {v.get('label', '')} sẽ đồng cung với Hóa Kỵ tại {alt_where}; "
                "theo bảng đang dùng thì không. Chỉ nêu đúng khác biệt vị trí đó — không suy ra cung "
                "kia 'nhẹ hơn', vì chưa có quy tắc có tên nào cho tương tác Khoa–Kỵ."
            )
    return lines


def _twin_note(period: dict, periods: list[dict]) -> str:
    """Whether a period repeats another period's (or the natal) tứ hóa — stated, never inferred.

    One line, used by both the đại vận overview and the per-period detail, so the two can never
    disagree. It names the twin's **stem and age span**, not just its index, and it states the
    natal comparison in both directions. The reading this answers listed a Giáp period's four
    transformations correctly and then wrote that they were "the same Nhâm transformation set as the
    14-23 period": a stem it does not have, and a decade it is not twinned with.
    """
    can = period.get("can", "?")
    natal_can = period.get("natalCan", "")
    twins = [
        t
        for t in (period.get("sameTuHoaAsDetail") or [])
        if _is_readable_index(periods, t.get("index", -1))
    ]
    if twins:
        named = "; ".join(
            f"đại vận {t['index']} ({t['startAge']}-{t['endAge']} tuổi, cung {t.get('palace', '')} "
            f"tại {t.get('branchName', '')}, can {t.get('can', '?')})"
            for t in twins
        )
        head = (
            f"• [LỚP TỬ VI] TRÙNG TỨ HÓA với {named} — cùng can cung {can} nên bộ tứ hóa giống hệt "
            "nhau; phải nói rõ là trùng, không luận như hai giai đoạn có ảnh hưởng khác nhau. Điều "
            "này CHỈ đúng ở lớp Tử Vi (Ngũ Hổ Độn gán 10 can cho 12 cung); ở lớp Bát Tự không có "
            "khái niệm trùng vận. "
        )
    else:
        head = (
            f"• [LỚP TỬ VI] KHÔNG trùng tứ hóa với bất kỳ đại vận nào khác trong danh sách (can cung "
            f"{can} không lặp lại) — cấm nói vận này 'cùng bộ' với một vận khác. "
        )
    if period.get("sameStemAsNatal"):
        head += (
            f"Can cung vận {can} TRÙNG can sinh {natal_can} (lớp Tử Vi): bộ tứ hóa của vận này đúng "
            "bằng bộ nguyên cục, nên đây là lúc bản chất sẵn có được khuếch đại."
        )
    else:
        head += (
            f"Can cung vận {can} KHÁC can sinh {natal_can} (lớp Tử Vi): bộ tứ hóa của vận này là bộ "
            "RIÊNG. CẤM viết rằng vận này lặp lại / khuếch đại tứ hóa bản mệnh, và cấm gán cho nó "
            "tên can của một vận khác."
        )
    return head


def _hoa_object_line(item: dict, layer_palace_key: str = "", layer_word: str = "") -> str:
    """One hóa rendered from the single resolved object — star, palaces, and its two relations.

    Every sentence about a transformation must come from here. The reading this replaces described
    the *same* annual Hóa Khoa two different ways on two consecutive pages (one page put it and the
    Hóa Kỵ both in Phúc Đức lưu; the next put it in Huynh Đệ lưu, correctly), because the two pages
    were written from prose rather than from one object.
    """
    natal = f"{item.get('palace', '')} ({item.get('branchName', '')})"
    layer = item.get(layer_palace_key, "") if layer_palace_key else ""
    where = f"cung gốc {natal}"
    if layer:
        where += f" → cung theo {layer_word} {layer}"
    rel = (
        f"quan hệ với Mệnh: {item.get('relMenh', '?')}; với Quan Lộc: {item.get('relQuan', '?')}"
    )
    gate = (
        ""
        if item.get("shapesCore", True)
        else " — KHÔNG liên hệ với Mệnh lẫn Quan Lộc: chỉ được nói là ẢNH HƯỞNG GIÁN TIẾP qua chính "
        f"cung {item.get('palace', '')}, CẤM viết rằng nó 'định hình tính cách' hay 'định hình sự "
        "nghiệp'"
    )
    return f"{item.get('label', '')} {item.get('star', '')}: {where}; {rel}{gate}"


def _tu_hoa_lines(chart: dict) -> list[str]:
    """The tứ hóa of every layer — natal, each readable đại vận and the viewing year — as objects.

    This is engine-computed, not model-inferred, and it is the single most error-prone thing in a
    reading: a period's four transformations follow the **stem of its own palace** (Ngũ Hổ Độn), so
    they differ from period to period and from the natal set. Handing the model the resolved table —
    plus the coincidences the engine detected (song Lộc, song Kỵ, Triệt/Tuần on the period palace) —
    removes the guesswork that produced wrong readings.

    Three faults were reported here and each one is answered by *stating* something rather than
    hoping. Ngũ Hổ Độn gives twelve palaces ten stems, so **two pairs of periods carry an identical
    set**, and the twin is now named with its stem and its age span rather than a bare index — a
    reading told only the index announced that a Giáp decade repeated "the same Nhâm set" as a
    decade forty years earlier. Each hóa lands in two palace layers at once and both are printed.
    And a hóa whose palace neither holds, trines nor faces Mệnh or Quan Lộc reaches them through
    nothing, so its relation is printed and the strong language is forbidden outright.
    """
    lines: list[str] = []
    seen_variance: set = set()

    natal_hoa = chart.get("tuHoa") or []
    if natal_hoa:
        lines.append(
            "TỨ HÓA NGUYÊN CỤC (đối tượng đã tính sẵn — mọi câu nói về tứ hóa PHẢI render từ đây; "
            "TUYỆT ĐỐI không mô tả tứ hóa bằng trí nhớ hay bằng câu tự viết, và không được nói hai "
            "hóa cùng vào một cung nếu bảng này ghi hai cung khác nhau):"
        )
        for item in natal_hoa:
            lines.append("    " + _hoa_object_line(item))
        lines.append(
            "    QUY TẮC PHÁT NGÔN THEO QUAN HỆ CUNG: chỉ được dùng ngôn ngữ 'định hình tính cách' / "
            "'định hình sự nghiệp' / 'trục chính của lá số' cho hóa nào có quan hệ đồng cung, tam "
            "hợp hoặc xung chiếu với Mệnh (hoặc với Quan Lộc khi nói về sự nghiệp). Hóa nào ghi "
            "'không liên hệ' thì phải hạ giọng thành 'ảnh hưởng gián tiếp qua cung <tên cung>' — "
            "lập luận trung tâm dựng trên một hóa không liên hệ là trộn tam hợp với phi tinh, và đó "
            "là lỗi đã bị bắt trên bản luận trước."
        )
    for caveat in chart.get("tuHoaCaveats") or []:
        lines.append("    ⚠ " + caveat)
    lines.extend(_variance_lines(chart.get("tuHoaVariance"), "tứ hóa nguyên cục", seen_variance))
    periods = [p for p in (chart.get("daiVan") or []) if int(p.get("startAge", 999)) <= _DAI_VAN_AGE_LIMIT]
    if periods:
        lines.append(
            "Tứ hóa theo từng ĐẠI VẬN (can của cung đại vận theo Ngũ Hổ Độn — KHÔNG phải can của "
            "năm dương lịch mở vận; dùng ĐÚNG bộ của vận đang luận). Mỗi hóa ghi hai lớp cung: "
            "'X nguyên cục → Y vận', tức cung theo lá số gốc và cung khi lấy chính cung đại vận làm "
            "Mệnh vận — phải luận cả hai lớp:"
        )
        for p in periods:
            head = (
                f"- Đại vận {p['index']} ({p['startAge']}-{p['endAge']} tuổi), cung {p['palace']} "
                f"tại {p['branchName']}, can {p.get('can', '?')}: "
                f"{_hoa_text(p.get('tuHoa'))}"
            )
            if p.get("voChinhDieu"):
                borrowed = ", ".join(p.get("borrowedStars") or []) or "không có"
                head += f" [vô chính diệu — mượn {borrowed} từ {p.get('borrowedFrom', '')}]"
            lines.append(head)
            lines.append("    " + _twin_note(p, periods))
            for item in p.get("tuHoa") or []:
                if item.get("palaceByVan"):
                    lines.append("    " + _hoa_object_line(item, "palaceByVan", "vận"))
            for note in p.get("tuHoaNotes") or []:
                lines.append(f"    • {note}")
            lines.extend(
                _variance_lines(
                    p.get("tuHoaVariance"),
                    f"đại vận {p['index']} ({p['startAge']}-{p['endAge']})",
                    seen_variance,
                )
            )
    luu = chart.get("luuNien") or {}
    if luu.get("tuHoa"):
        view = chart.get("viewYear") or {}
        lines.append(
            f"Tứ hóa LƯU NIÊN năm xem ({view.get('yearName', '')}, can {luu.get('can', '')}), "
            f"Lưu Mệnh tại chi {luu.get('menhBranch', '')} (cung gốc {luu.get('menhPalace', '')}) — "
            "cũng là đối tượng đã tính sẵn, mỗi hóa CHỈ có một cung theo năm, không được gán hai lần:"
        )
        for item in luu.get("tuHoa") or []:
            lines.append("    " + _hoa_object_line(item, "palaceByYear", "năm"))
        for note in luu.get("notes") or []:
            lines.append(f"    • {note}")
        lines.extend(_variance_lines(luu.get("tuHoaVariance"), "lưu niên", seen_variance))
    return lines


def _star_index_lines(chart: dict) -> list[str]:
    """A star → palace lookup table, so "where is X?" is a lookup and never a calculation.

    The palace list above already contains every placement, but it is keyed the wrong way round for
    the question a reader actually asks ("where is Tả Phụ?"), which meant answering it involved
    scanning twelve lines — and the model took the shortcut of re-deriving the position instead, from
    the wrong birth month. Keyed by star it is one hop, and the answer is impossible to get wrong
    without visibly contradicting a line that names the star.
    """
    index: dict[str, str] = {}
    for palace in chart.get("palaces") or []:
        for star in palace.get("stars") or []:
            name = str(star.get("name") or "").strip()
            if not name:
                continue
            where = f"{palace.get('name', '')} ({palace.get('branchName', '')})"
            bright = star.get("bright")
            index[name] = f"{where}{f' [{bright}]' if bright else ''}"
    if not index:
        return []
    entries = "; ".join(f"{name} = {where}" for name, where in sorted(index.items()))
    return [
        "BẢNG TRA SAO → CUNG (bắt buộc tra ở đây, không được tính lại; sao nào không có trong bảng "
        "này thì không có trên lá số): " + entries + "."
    ]


def _brief_for(chart: dict, lang: str, period_index: int | None = None,
               focus_layer: str | None = None, all_periods: bool = False,
               lock_scope: tuple[str, ...] = ()) -> str:
    """The chart brief the model reads, plus — in English — the star names the chart board shows.

    The engine is Vietnamese to the bone, so an English reading used to describe "Thiên Đồng (Đắc)"
    while the chart printed beside it said "Heavenly Harmony (Thiên Đồng)": the reader had to
    cross-reference two vocabularies to check a single claim, which is exactly what a reading must
    never make them do. The glossary handed over here is the *same* deterministic table
    ``translate.py`` uses for the board, so the prose and the picture agree by construction.

    Imported lazily because ``translate`` imports this module.
    """
    brief = _chart_brief(chart, period_index, focus_layer, all_periods, lock_scope)
    if _norm_lang(lang) != "en":
        return brief
    try:
        from .translate import _STAR_EN, _PALACE_EN  # noqa: PLC0415 — avoids a circular import.
    except ImportError:  # pragma: no cover — translate is part of the app, but never fail a reading.
        return brief
    names: list[str] = []
    seen: set[str] = set()
    for palace in chart.get("palaces") or []:
        for star in palace.get("stars") or []:
            name = str(star.get("name") or "")
            base = name[2:] if name.startswith("L.") else name
            english = _STAR_EN.get(base)
            if english and base not in seen:
                seen.add(base)
                names.append(f"{base} = {english}")
    if not names:
        return brief
    palaces = "; ".join(f"{vi} = {en}" for vi, en in _PALACE_EN.items())
    return (
        brief
        + "\n\nENGLISH NAMES — the chart board shown to this reader is labelled with these exact "
        "names, so use them and never a name of your own. Write each star as its English name with "
        "the Vietnamese in parentheses the FIRST time it appears in a section (the table already "
        "carries that form), and the same for palaces.\nStars: "
        + "; ".join(names)
        + ".\nPalaces: "
        + palaces
        + "."
    )


# --- The summary layer is a whole-life overview, never a report on one year ----------------------
#
# The reader asked for this in as many words: in the per-aspect sections the *overview* should speak
# about the chart as a whole, not go deep on a single year such as 2026 or any one moment; a year or
# a đại vận is welcome once they open the detailed reading. The persona pushes the viewing year hard
# — rightly, for the year's own section — and that pull was reaching the summaries, so every glance a
# reader takes first was being framed on one year. The scope is therefore stated per layer instead of
# hoping the two instructions balance.
# --- The pipeline rule: the narrative model is the LAST stage, and only the last stage -------------
#
# Everything above tells the model not to re-derive a *placement*. This says the same thing about the
# three other technical acts it kept performing anyway, because forbidding one and not the others left
# the class of error open: it named branch relations the engine never asserted, decided for itself
# which palace a configuration "hit" (natal? vận? lưu?), and joined two facts into a conclusion no
# rule licensed. Those are stages 3, 4 and 5 of the pipeline, and they belong to the engine.
#
# The engine now hands over finished answers for all of them — the canonical fact table, the palace
# label per layer, and a synthesis record per licensed conclusion — so this rule costs the reading
# nothing it should have had. What is left for the model is the job it is actually good at: turning
# an approved conclusion into Vietnamese a person wants to read.
_PIPELINE_RULE_VI = (
    " DÂY CHUYỀN XỬ LÝ — BẠN LÀ KHÂU CUỐI CÙNG: dữ liệu gốc → tính toán chuẩn → DỮ KIỆN CHUẨN → "
    "khớp quy tắc → tổng hợp đã được cấp phép → BẢN LUẬN (phần của bạn). Bạn KHÔNG được làm bốn "
    "việc của các khâu trước: (1) không tự an sao hay tính lại vị trí; (2) không tự gọi tên quan hệ "
    "giữa hai địa chi — lục hợp, lục xung, tam hợp, lục hại, tương hình, tương phá chỉ được nói khi "
    "bảng DỮ KIỆN CHUẨN đã ghi đúng tên đó; (3) không tự quyết định một thế sao rơi vào cung nào — một địa chi mang tên "
    "cung khác nhau ở mỗi lớp, hãy chép đúng nhãn engine đã render; (4) không tự ghép hai dữ kiện "
    "thành một kết luận: chỉ những bản ghi tổng hợp ĐÃ ĐƯỢC CẤP PHÉP mới được diễn đạt thành câu "
    "kết luận, còn lại phải đọc rời từng dữ kiện. Cũng không được tự chọn trường phái hay tự đặt ra "
    "quy tắc mới, kể cả khi bạn biết một thuyết phổ biến khác. "
    "GIỌNG VĂN CỦA PHẦN LUẬN: viết cho người đọc bình thường, chỉ giữ lại lượng thuật ngữ vừa đủ để "
    "câu có căn cứ. KHÔNG chèn mã quy tắc, tên nguồn, số phiên bản hay mã span vào phần luận — toàn "
    "bộ phần đó đã có mục riêng “Cơ sở luận giải & quy tắc áp dụng” ở cuối bản đọc."
)

_PIPELINE_RULE_EN = (
    " PROCESSING PIPELINE — YOU ARE THE LAST STAGE: raw birth data → canonical calculations → "
    "CANONICAL FACTS → rule matching → approved synthesis → NARRATIVE (your part). You may not do "
    "the earlier stages' work: (1) never recompute a placement; (2) never name a relation between "
    "two branches yourself — lục hợp, lục xung, tam hợp, lục hại, tương hình and tương phá may be "
    "stated only when the "
    "CANONICAL FACTS table already names them; (3) never decide which palace a configuration lands "
    "in — one branch carries a different palace name in each layer, so copy the engine's rendered "
    "label; (4) never join two facts into one conclusion: only an APPROVED synthesis record may be "
    "written as a conclusion, and everything else is read fact by fact. Never pick a school or coin "
    "a rule of your own, even if you know a widely held alternative. "
    "TONE: write for an ordinary reader and keep only as much technical vocabulary as a claim needs. "
    "Never put rule ids, source ids, versions or span ids in the reading itself — they have their "
    "own section, 'Basis of interpretation & rules applied', at the end."
)

_BASE_PERSONA = _BASE_PERSONA + _PIPELINE_RULE_VI
_BASE_PERSONA_EN = _BASE_PERSONA_EN + _PIPELINE_RULE_EN

_SUMMARY_SCOPE_VI = (
    "PHẠM VI CỦA PHẦN TÓM TẮT: đây là cái nhìn TỔNG QUAN TRỌN ĐỜI cho từng khía cạnh, đọc từ lá số "
    "gốc — KHÔNG lấy năm xem hay bất kỳ một năm, một đại vận cụ thể nào làm khung, không mở đầu bằng "
    "năm xem, không liệt kê năm, không dựng câu quanh sao 'L.' hay tứ hóa lưu niên. KHÔNG khóa nào "
    "được nhắc tới năm xem, dù chỉ một mệnh đề phụ ở cuối câu: phần tóm tắt nói cái đúng cho cả đời "
    "người theo cung đó. Diễn biến theo năm và theo vận đã có mục Đại vận, mục Năm xem, và phần luận "
    "giải chi tiết mà người xem tự mở khi muốn — ở đó nói về một năm hay một đại vận thì hoàn toàn "
    "hợp lệ. "
    "Nếu dữ liệu lá số có dòng 'ĐẶC ĐIỂM CẤU TRÚC LỚN NHẤT CỦA LÁ SỐ NÀY' (tam hợp Mệnh–Tài–Quan "
    "khuyết) thì BA khóa \"tong_quan\", \"cong_viec\" và \"tai_bach\" mỗi khóa BẮT BUỘC dành một câu "
    "cho thế tam hợp đó và hệ quả chung của nó — ba khóa này được viết 3-4 câu thay vì 2-3 để đủ "
    "chỗ. Tương tự, nếu có dòng 'CHIẾU TRONG TAM HỢP' thì khóa \"tai_bach\" phải gọi tên sao đang "
    "chiếu (Lộc Tồn hoặc hóa) dù nó đóng ở cung khác. "
    "Riêng khóa \"suc_khoe\" phải nói về THỂ TRẠNG NỀN theo cung Tật Ách bản mệnh (chính tinh, độ "
    "sáng, Tuần/Triệt, sát tinh, cung xung chiếu) — không được biến thành bản luận sức khỏe của năm "
    "xem. "
)

_SUMMARY_SCOPE_EN = (
    "SCOPE OF THIS SUMMARY LAYER: each value is a WHOLE-LIFE overview of that aspect, read from the "
    "natal chart — do NOT frame it on the viewing year or on any single year or major period, do not "
    "open with the viewing year, do not list years, and do not build sentences around the 'L.' annual "
    "stars or the annual transformations. NO key may mention the viewing year at all, not even as a "
    "trailing clause: a summary says what holds across the life for that palace. Year and period "
    "movement have their own Đại vận and viewing-year sections, and the detailed reading the reader "
    "opens on demand — talking about a specific year or period is perfectly fine there. "
    "If the chart data carries the line 'ĐẶC ĐIỂM CẤU TRÚC LỚN NHẤT CỦA LÁ SỐ NÀY' (a deficient "
    "Mệnh–Tài–Quan trine), then the three keys \"tong_quan\", \"cong_viec\" and \"tai_bach\" must "
    "EACH spend one sentence on that trine and its shared consequence — those three may run to 3-4 "
    "sentences instead of 2-3 to make room. Likewise, if a 'CHIẾU TRONG TAM HỢP' line is present, "
    "\"tai_bach\" must name the star shining across the trine (Lộc Tồn or a transformation) even "
    "though it is placed in another palace. "
    "For \"suc_khoe\" describe the BASELINE constitution from the natal Tật Ách palace (its major "
    "stars and brightness, any Tuần/Triệt, the malefics, the facing palace) — never turn it into a "
    "reading of the viewing year's health. "
)


# --- the summary layer, delivered in groups -----------------------------------
#
# All eleven summaries in one call is one 20-40s wait before the reader sees a single word, and one
# failure mode: if that call times out, the whole panel says "connection error" and nothing was read.
# So the layer is generated in **groups**, each its own call, and the client renders each group the
# moment it lands (see ``api.interpret_group`` and ``runLoadAspects`` in the client).
#
# The grouping is not arbitrary:
#   * Mệnh–Tài–Quan (``tong_quan``/``cong_viec``/``tai_bach``) stay in **one** group, because the
#     deficient-trine directive in the brief requires each of those three to spend a sentence on the
#     same structure — split across calls they would argue it independently and repeat each other.
#   * The first group is what a reader looks at first, so it is the one that must arrive fastest.
#   * A group is 2-3 aspects: small enough to answer in a few seconds, large enough that the brief
#     (by far the biggest part of the input) is not re-sent eleven times.
SUMMARY_GROUPS: list[list[str]] = [
    ["tong_quan", "cong_viec", "tai_bach"],
    ["suc_khoe", "hon_nhan", "gia_dinh"],
    ["ban_be", "phuc_duc", "dien_trach"],
    ["tu_tuc", "huynh_de"],
]

# An aspect absent from every group would simply never be summarised, and the failure is silent —
# the panel would just be missing a card. Adding an aspect already means touching several lists
# (see the rebuild spec), so the groups are reconciled with :data:`_ASPECTS` at import and anything
# new lands in a trailing group of its own rather than disappearing.
_grouped_keys = {key for group in SUMMARY_GROUPS for key in group}
_ungrouped_keys = [key for key, _ in _ASPECTS if key not in _grouped_keys]
if _ungrouped_keys:
    SUMMARY_GROUPS.append(_ungrouped_keys)


def summary_groups() -> list[list[str]]:
    """The aspect keys per summary group, in the order they should be requested."""
    return [list(group) for group in SUMMARY_GROUPS]


def summary_group(index: int) -> list[str]:
    """The keys of one summary group, or ``[]`` when ``index`` is out of range."""
    if 0 <= index < len(SUMMARY_GROUPS):
        return list(SUMMARY_GROUPS[index])
    return []


def interpret_aspects(chart: dict, lang: str = "vi") -> dict:
    """Concise summary of every life aspect; returns ``{key: summary}``.

    This is the *summary-first* layer: each value is a short 2-3 sentence overview so the reader sees
    every aspect at a glance, then clicks one to fetch the deep reading via
    :func:`interpret_aspect_detail`.

    One call for all eleven. The client asks for :data:`SUMMARY_GROUPS` instead so it can show the
    first summaries within seconds; this whole-panel form remains for the batch clients (and as the
    client's fallback when the grouped route is unavailable).
    """
    return interpret_aspects_subset(chart, [key for key, _ in _ASPECTS], lang)


def interpret_aspects_subset(chart: dict, wanted: list[str], lang: str = "vi") -> dict:
    """Concise summaries for **some** aspects; returns ``{key: summary}`` for the keys asked for.

    Identical prompt to the whole-panel version, restricted to ``wanted`` — so a group of three is
    read exactly as it would have been inside the batch of eleven, just sooner. Unknown keys are
    ignored; an empty selection returns ``{}`` without calling the model.
    """
    lang = _norm_lang(lang)
    selected = [(k, label) for k, label in _ASPECTS if k in set(wanted or ())]
    if not selected:
        return {}
    # The aspect summaries read the chart itself, so the natal board is this section's layer. The
    # controller says so; the model is never left to infer which layer a palace name belongs to.
    brief = _brief_for(
        chart, lang, focus_layer=synthesis.LAYER_NATAL,
        lock_scope=tuple(k for k, _ in selected),
    )
    keys = ", ".join(f'"{k}"' for k, _ in selected)
    count = len(selected)
    if lang == "en":
        labels = "; ".join(
            f"{k} = {_ASPECT_LABELS_EN[k]} (palace {_ASPECT_PALACE[k]})" for k, _ in selected
        )
        instructions = (
            _BASE_PERSONA_EN
            + f" Summarise the chart across {count} life aspects. Return ONLY a single valid JSON "
            + f"object with exactly these keys: {keys}. Meaning of the keys, with the palace each one "
            + f"is read from: {labels}. "
            + "Each value is a CONCISE 2-3 sentence summary in English capturing the core of that "
            + "aspect and its single most important point; the reader will open a detailed reading "
            + "separately, so do not try to be exhaustive here. "
            + "Read each aspect from ITS OWN palace, lead with that palace's major stars and their "
            + "brightness (and any Tuần/Triệt covering it), and make every summary say something "
            + "that could only be said about THIS chart — no two summaries may make the same point. "
            + "THE LAST SENTENCE OF EVERY KEY MUST BE PLAIN LANGUAGE: close by saying what that "
            + "aspect means for the person's life in words a reader who has never read Tử Vi will "
            + "understand — no star names, no palace names, and none of the words Tuần, Triệt, hóa, "
            + "miếu, vượng, hãm, tam hợp, xung chiếu, cách cục, transformation, trine, facing "
            + "palace. It must be specific enough that the reader could agree or disagree with it, "
            + "never a sentence that stays true when you swap the subject. "
            + _SUMMARY_SCOPE_EN
            + "Add nothing outside the JSON object."
        )
    else:
        labels = "; ".join(f"{k} = {label} (cung {_ASPECT_PALACE[k]})" for k, label in selected)
        instructions = (
            _BASE_PERSONA
            + f" Hãy TÓM TẮT lá số theo {count} khía cạnh. Trả về DUY NHẤT một đối tượng JSON hợp lệ, "
            + f"với đúng các khóa: {keys}. Ý nghĩa các khóa, kèm cung phải đọc cho từng khóa: {labels}. "
            + "Mỗi giá trị là một đoạn TÓM TẮT ngắn gọn 2-3 câu tiếng Việt nêu cốt lõi của khía cạnh "
            + "đó và điểm quan trọng nhất; người xem sẽ mở phần luận giải chi tiết riêng, nên không "
            + "cần liệt kê đầy đủ ở đây. "
            + "Mỗi khóa phải đọc ĐÚNG CUNG CỦA NÓ, mở đầu bằng chính tinh và độ sáng tại cung đó "
            + "(kèm Tuần/Triệt nếu có đè lên cung), và phải nói được điều chỉ đúng với lá số NÀY — "
            + "không khóa nào được lặp lại ý của khóa khác. "
            + "CÂU CUỐI CỦA MỖI KHÓA PHẢI LÀ MỘT CÂU LỜI THƯỜNG: chốt lại ý nghĩa đời sống của khía "
            + "cạnh đó bằng từ ngữ người chưa từng đọc Tử Vi vẫn hiểu — không tên sao, không tên "
            + "cung, không dùng các chữ Tuần, Triệt, hóa, miếu, vượng, hãm, tam hợp, xung chiếu, "
            + "cách cục. Câu đó phải cụ thể đến mức người đọc có thể gật đầu hoặc phản đối, không "
            + "được là câu đổi tên ai cũng đúng. "
            + _SUMMARY_SCOPE_VI
            + "Không thêm chữ nào ngoài đối tượng JSON."
        )
    raw = _respond(instructions, brief, _MAX_OUTPUT_TOKENS)
    data = _parse_json_object(raw)
    result = {}
    for key, label in selected:
        value = data.get(key)
        result[key] = value.strip() if isinstance(value, str) and value.strip() else ""
    # The JSON envelope cannot be regenerated per aspect cheaply, so each aspect's prose is validated
    # on its own and offending sentences are dropped. Silent survival is the one outcome ruled out.
    # The focus layer is deliberately NOT enforced here: with no regeneration available, requiring a
    # label would delete a sentence rather than fix it. Label grammar and palace correctness — the
    # two checks that catch a wrong claim rather than a wrong wording — still apply.
    for key, text in list(result.items()):
        if not text:
            continue
        result[key] = _clean_output(_repair(text, chart), lang)
        text = result[key]
        try:
            violations = synthesis.validate_narrative(text, chart)
        except Exception:  # pragma: no cover — a reading must not fail because the validator did.
            _log.exception("fate_reader: synthesis validator failed on aspect %s", key)
            continue
        if violations:
            _log.warning(
                "fate_reader: aspect %s violated %s — dropping those sentences",
                key,
                sorted({v.get("code", "") for v in violations}),
            )
            result[key] = synthesis.strip_violations(text, violations)
    if not any(result.values()):
        raise LLMError("Mô hình không trả về nội dung luận giải hợp lệ.")
    return result


def _birth_year(chart: dict) -> int:
    """The lunar birth year — âm-age 1 falls on this civil year (viewYear.age confirms the +1)."""
    return int(chart["lunar"]["year"])


def _eligible_dai_van(chart: dict) -> list[dict]:
    """The major periods worth reading — those beginning at or before :data:`_DAI_VAN_AGE_LIMIT`."""
    periods = chart.get("daiVan") or []
    return [p for p in periods if int(p.get("startAge", 999)) <= _DAI_VAN_AGE_LIMIT]


def _period_years(chart: dict, period: dict) -> list[dict]:
    """Every year of a period with its **cung hạn already named** — never truncated, never derived.

    A year's palace inside a đại vận is the year branch read against that period's Mệnh vận, and the
    labels always run nghịch (``tuvi.layer_palace_name``). Left to write the year lines itself, a
    reading laid them out thuận while the same section's heading was nghịch — ten of the twelve
    palaces of that decade under the wrong name, inside one page. So each year arrives with its
    branch, its cung hạn and its natal palace already resolved.
    """
    birth_year = _birth_year(chart)
    menh_branch = int(period.get("menhBranch", period.get("branch", 0)))
    out = []
    for age in range(int(period["startAge"]), int(period["endAge"]) + 1):
        year = birth_year + age - 1
        _, chi = year_can_chi(year)
        out.append(
            {
                "year": year,
                "name": year_can_chi_name(year),
                "age": age,
                "branch": chi,
                "hanPalace": layer_palace_name(chi, menh_branch),
                "natalPalace": next(
                    (
                        h.get("natalPalace", "")
                        for h in period.get("hanPalaces") or []
                        if int(h.get("branch", -1)) == chi
                    ),
                    "",
                ),
            }
        )
    return out


def dai_van_periods(chart: dict) -> list[dict]:
    """Metadata for the readable periods (pure maths, no model call) so the client can list them.

    Each item carries the civil-year span alongside the age span, so a button can read e.g.
    "Đại vận 3 · 22–31 tuổi (2003–2012)".
    """
    birth_year = _birth_year(chart)
    out = []
    for p in _eligible_dai_van(chart):
        # The full ten-year span, exactly as the lá số grid prints it. Clamping the boundary period
        # here is what made the label ("74–80 tuổi") contradict the chart cell ("ĐH 8 · 74–83").
        end_age = int(p["endAge"])
        out.append(
            {
                "index": p["index"],
                "startAge": p["startAge"],
                "endAge": end_age,
                "startYear": birth_year + int(p["startAge"]) - 1,
                "endYear": birth_year + end_age - 1,
                "palace": p["palace"],
                "branchName": p["branchName"],
                "menhBranch": p.get("menhBranch"),
                "menhPalace": p.get("menhPalace", ""),
                "can": p.get("can", ""),
                "stars": list(p.get("stars") or []),
                "voChinhDieu": bool(p.get("voChinhDieu")),
                "borrowedStars": list(p.get("borrowedStars") or []),
                "borrowedFrom": p.get("borrowedFrom", ""),
                # The period's own tứ hóa, so the button can show which stem it is read under and the
                # reader can check the reading against it.
                "tuHoa": list(p.get("tuHoa") or []),
                # The Mậu/Canh/Nhâm school choice behind this period's hóa, when there is one, so the
                # UI can flag the period as school-dependent without recasting the chart.
                "tuHoaVariance": list(p.get("tuHoaVariance") or []),
                "cachCucSatTinh": list(p.get("cachCucSatTinh") or []),
                # The other period(s) sharing this one's stem, hence its exact tứ hóa set.
                "sameTuHoaAs": list(p.get("sameTuHoaAs") or []),
            }
        )
    return out


# --- "Tính cách tổng quan" is a lifelong portrait, not a report on this year ----------------------
#
# The persona pushes the viewing year hard — deliberately, because a reader opening the app wants to
# know about *now*, and the annual layer used to be buried in a side sentence. But that pull reaches
# every aspect prompt, and on the personality reading it is simply wrong: asked who someone is, the
# reading came back organised around 2026, its stars and its tứ hóa. Character is what the natal
# chart says, and a year cannot change it — only how it is currently expressed. So this aspect gets
# an explicit override rather than relying on the model to weigh two competing instructions.
# What each palace is actually asked about, so a section reads its own ground instead of drifting
# into the neighbouring one. Only the aspects that take the generic instruction need an entry;
# tong_quan, tai_bach and suc_khoe carry notes of their own.
_ASPECT_FOCUS_VI = {
    "hon_nhan": (
        " Nói về cách người này chọn bạn đời và sống trong hôn nhân, thời điểm dễ thành, và điều gì "
        "trong lá số làm quan hệ căng — không nói thay phần tính cách."
    ),
    "ban_be": (
        " Nói về chất lượng của người xung quanh (cấp dưới, đồng nghiệp, bạn), người này được giúp "
        "hay bị dựa vào, và cách giao tiếp thực tế — không kết luận chung chung kiểu 'cần cởi mở hơn'."
    ),
    "gia_dinh": (
        " Đọc cung Phụ Mẫu: quan hệ với cha mẹ và người trên, sự nâng đỡ hay áp lực từ họ, và thời "
        "điểm quan hệ đó chuyển."
    ),
    "phuc_duc": (
        " Cung Phúc Đức nói về đời sống nội tâm, phúc phần thừa hưởng, cái người này thấy là 'đủ', và "
        "gốc của bất an hay bình an — đây cũng là cung mà tiền bạc và sức khỏe đều soi vào, nên nêu rõ "
        "chỗ nó chạm sang hai lĩnh vực đó."
    ),
    "dien_trach": (
        " Cung Điền Trạch là kho của cải và nhà cửa: tài sản có giữ được không, nhà đất mua hay thừa "
        "kế, môi trường sống, và các vận mà tứ hóa rơi vào đây."
    ),
    "tu_tuc": (
        " Cung Tử Tức nói về con cái và cả sức sáng tạo: quan hệ với con theo lá số, thời điểm thuận, "
        "và điều cần lưu ý — viết nhẹ tay, không phán về khả năng sinh sản."
    ),
    "huynh_de": (
        " Cung Huynh Đệ nói về anh chị em và cả cộng sự ngang hàng: nương tựa được hay không, ai là "
        "người gánh, và thời điểm quan hệ đó đổi."
    ),
}

_ASPECT_FOCUS_EN = {
    "hon_nhan": (
        " Speak to how this person chooses a partner and behaves inside a marriage, when it is most "
        "likely to settle, and what in the chart strains it — do not restate the personality section."
    ),
    "ban_be": (
        " Speak to the quality of the people around them (subordinates, colleagues, friends), whether "
        "they are supported or leaned on, and how they actually communicate — no generic 'be more open'."
    ),
    "gia_dinh": (
        " Read the Phụ Mẫu palace: the relationship with parents and elders, the support or pressure "
        "coming from them, and when that relationship shifts."
    ),
    "phuc_duc": (
        " Phúc Đức is the inner life, inherited fortune, what this person counts as 'enough', and "
        "where unease or peace comes from — money and health both look into this palace, so say where "
        "it touches those two."
    ),
    "dien_trach": (
        " Điền Trạch is the store of wealth and the home: whether assets are kept, property bought or "
        "inherited, the living environment, and the periods whose transformations land here."
    ),
    "tu_tuc": (
        " Tử Tức covers children and creative offspring: what the chart says about children and the "
        "relationship with them, favourable timing, and what to watch — written gently, with no "
        "verdict on fertility."
    ),
    "huynh_de": (
        " Huynh Đệ covers siblings and equal-standing partners: whether they can be relied on, who "
        "carries whom, and when that changes."
    ),
}

_TONG_QUAN_NOTE_VI = (
    " Riêng về tính cách, đây là CHÂN DUNG TRỌN ĐỜI, KHÔNG phải bản luận của một năm. Hãy luận từ "
    "chính tinh và độ sáng tại Mệnh, cung Thân, cung Thiên Di xung chiếu, các sát tinh tại Mệnh và "
    "thế giáp Mệnh, cách cục, tứ hóa BẢN MỆNH, sao chủ Mệnh/chủ Thân và ngũ hành bát tự — tức những "
    "gì theo người ta suốt đời. TUYỆT ĐỐI KHÔNG lấy năm xem làm khung, không mở đầu bằng năm xem, "
    "không liệt kê các năm, và không dựng đoạn văn quanh tứ hóa lưu niên hay các sao 'L.'. Nếu lớp "
    "lưu niên thật sự làm thay đổi cách bộc lộ tính cách thì chỉ được nhắc TỐI ĐA MỘT câu ở cuối, "
    "nói rõ đó là biểu hiện nhất thời của năm chứ không phải bản chất; nếu không có gì đáng nói thì "
    "bỏ hẳn. Diễn biến theo năm và theo vận đã có mục Đại vận và mục Năm xem riêng."
)

_TONG_QUAN_NOTE_EN = (
    " For personality specifically, this is a LIFELONG PORTRAIT, not a reading of one year. Work "
    "from the major stars and their brightness in Mệnh, the Thân palace, the facing Thiên Di palace, "
    "the malefics sitting in Mệnh and the giáp cách around it, the cách cục, the NATAL four "
    "transformations, the sao chủ Mệnh / chủ Thân and the bát tự element balance — the things that "
    "stay with a person for life. Do NOT frame it around the viewing year, do not open with that "
    "year, do not list years, and do not build paragraphs around the annual transformations or the "
    "'L.' annual stars. If the annual layer genuinely changes how the character is currently "
    "expressed, you may spend AT MOST ONE closing sentence on it, saying plainly that it is a "
    "passing expression rather than the nature itself; if there is nothing worth saying, leave it "
    "out. Year-by-year and period movement have their own Đại vận and viewing-year sections."
)


# --- Saying it in words the reader actually uses --------------------------------------------------
#
# The deep aspect reading was correct and unreadable at the same time. Every paragraph named the
# stars, their brightness, the Tuần/Triệt and the tứ hóa — and then stopped, leaving the reader to
# work out for themselves what "Tử Vi (Vượng), Thiên Tướng (Vượng), Địa Kiếp tại Quan Lộc" is
# supposed to mean for a career. The app owner put it plainly: the reading is too technical and has
# no plain-language interpretation, so keep the technical argument but end with a conclusion an
# ordinary reader can act on.
#
# So the shape is deliberately two-layer, and the layers are not interchangeable:
#
# * **Inside the body** the technical claim stays exactly as it was, but each paragraph must carry
#   at least one sentence translating it into ordinary life — written as "fact → what that means",
#   because the arrow is what stops the model from simply restating the jargon in longer jargon.
# * **At the end**, a "Nói gọn" block of 3-5 one-line takeaways with NO terminology at all. It is a
#   separate block rather than a final paragraph so the reader can skip straight to it, and so the
#   renderer can lift it out of the prose and show it as the conclusion it is.
#
# The banned-vocabulary list is spelled out rather than left to "avoid jargon": asked only to be
# accessible, a model keeps the star names and merely adds adjectives, which is the failure this
# replaces. The block is also barred from introducing anything the body did not argue — a plain
# summary that says something new is not a summary, it is an unsourced claim in easier words.
PLAIN_LABEL_VI = "Nói gọn"
PLAIN_LABEL_EN = "In plain words"

_PLAIN_BODY_VI = (
    " DỊCH NGAY SANG LỜI THƯỜNG (áp dụng cho toàn bộ phần luận): giữ nguyên phần kĩ thuật — tên "
    "sao, độ sáng, Tuần/Triệt, tứ hóa, tên cung — nhưng MỖI đoạn phải có ít nhất MỘT câu dịch dữ "
    "kiện kĩ thuật đó sang đời sống thật, bằng từ ngữ người chưa từng đọc Tử Vi vẫn hiểu. Viết "
    "theo lối 'dữ kiện kĩ thuật → điều đó nghĩa là gì trong đời sống', dùng đúng dấu '→' để nối. "
    "Câu lời thường phải ngắn và dứt khoát, nói về việc người này hợp gì, không hợp gì, thường gặp "
    "chuyện gì, nên chọn thế nào — không được là câu đổi tên ai cũng đúng."
)

_PLAIN_CLOSE_VI = (
    f" BẮT BUỘC KẾT THÚC BẰNG KHỐI '{PLAIN_LABEL_VI}': sau phần luận kĩ thuật, viết một dòng riêng "
    f"đúng bằng '{PLAIN_LABEL_VI}:' rồi 3-5 dòng, mỗi dòng bắt đầu bằng '– ' và chỉ gồm MỘT câu "
    "(nhiều nhất hai câu rất ngắn). Đây là phần kết luận dành cho người chưa từng đọc Tử Vi: "
    "TUYỆT ĐỐI không có tên sao, không tên cung, không dùng các chữ Tuần, Triệt, hóa, Lộc, Quyền, "
    "Khoa, Kỵ, miếu, vượng, đắc, bình, hãm, tam hợp, xung chiếu, cách cục, ngũ hành, đại vận, lưu "
    "niên hay bất kỳ thuật ngữ nào khác của môn này. Mỗi dòng nói MỘT điều cụ thể về đời sống — "
    "cái gì hợp, cái gì không hợp, chuyện gì lặp lại, nên chọn thế nào — cụ thể đến mức người đọc "
    "có thể gật đầu hoặc phản đối. Chỉ được chốt lại những gì đã luận ở trên, không thêm luận cứ "
    "mới, không chép lại nguyên văn câu nào ở trên, không dọa, và không khuyên sáo rỗng kiểu 'nên "
    "cân bằng công việc và nghỉ ngơi'. Khối này cũng phải tuân các KHÓA ĐỌC BẮT BUỘC của lá số: "
    "không được nói người này không có sức tự hồi nếu nhật chủ thông căn, và nếu đã nói về sức tự "
    "thân mạnh thì phải nói cả vế phần chia với người ngang hàng. Nếu cần nêu thời điểm thì dùng "
    "tuổi hoặc năm dương lịch, không gọi tên vận."
)

_PLAIN_BODY_EN = (
    " TRANSLATE AS YOU GO (applies to the whole reading): keep the technical argument — star names, "
    "brightness, Tuần/Triệt, the transformations, palace names — but EVERY paragraph must carry at "
    "least ONE sentence turning that evidence into ordinary life, in words a reader who has never "
    "read Tử Vi will understand. Write it as 'technical fact → what that means in real life', using "
    "the '→' arrow to join the two. The plain sentence must be short and definite — what this "
    "person suits, what they do not, what keeps recurring, how they should choose — never a "
    "sentence that stays true when you swap the subject."
)

_PLAIN_CLOSE_EN = (
    f" YOU MUST END WITH AN '{PLAIN_LABEL_EN}' BLOCK: after the technical reading, write a line of "
    f"its own reading exactly '{PLAIN_LABEL_EN}:', then 3-5 lines, each starting with '– ' and "
    "holding ONE sentence (at most two very short ones). This is the conclusion for a reader who "
    "has never read Tử Vi: it may contain NO star names, NO palace names, and none of the words "
    "Tuần, Triệt, hóa, Lộc, Quyền, Khoa, Kỵ, miếu, vượng, đắc, bình, hãm, tam hợp, xung chiếu, cách "
    "cục, ngũ hành, đại vận, lưu niên, transformation, trine, facing palace, major period — no "
    "terminology of this subject at all. Each line makes ONE concrete point about the person's life "
    "— what suits them, what does not, what keeps recurring, how to choose — specific enough that "
    "the reader could agree or disagree with it. Conclude only what the reading above argued: add "
    "no new evidence, repeat no sentence from above verbatim, do not alarm, and no empty advice of "
    "the 'balance work and rest' kind. This block must also obey the chart's mandatory reading "
    "locks: never say this person cannot restore themselves when the day master is rooted, and if "
    "you say their own strength is considerable, say the dividing-with-equals half as well. If you "
    "need to place something in time, use an age or a calendar year, never a period's name."
)



def interpret_aspect_detail(chart: dict, key: str, lang: str = "vi") -> str:
    """A deep, structured reading of ONE life aspect, fetched on demand when the reader expands it.

    Where :func:`interpret_aspects` gives a glance, this goes deep in the style the app owner asked
    for: it grounds every claim in the chart's own data (the stars in the relevant palace and its
    trine/opposition, the ngũ hành balance and any excess/deficiency, the branch relationships
    — xung/hình/phá/hại — and the đại vận timeline), names concrete favourable and cautious periods
    (age ranges, đại vận, and calendar years where the chart supports it), and, for health, breaks the
    body down by the Five Elements. Returns structured free text (short paragraphs, each opening with
    a bold-able lead-in), not JSON.
    """
    lang = _norm_lang(lang)
    if key not in dict(_ASPECTS):
        raise LLMError(
            "Khía cạnh không hợp lệ." if lang != "en" else "That aspect is not recognised."
        )
    brief = _brief_for(chart, lang, focus_layer=synthesis.LAYER_NATAL, lock_scope=(key,))
    if lang == "en":
        label = _ASPECT_LABELS_EN[key]
        if key == "suc_khoe":
            aspect_note = (
                " For health specifically, START from the natal Tật Ách palace — its major stars and "
                "their exact brightness (or, if it has none, the stars it borrows and from where), "
                "any Tuần/Triệt covering it, then the malefics sitting there, and only then up to "
                "three minor stars. Say what KIND of wear the chart implies (sudden versus "
                "long-smouldering; which system is involved) and why, from those stars. Then analyse "
                "the body through the Five Elements: take each element in EXCESS or DEFICIENCY and "
                "map it to the organs and tendencies it governs (Metal -> lungs, respiratory tract, "
                "skin; Water -> kidneys, circulation, cold extremities, low blood pressure and a "
                "tendency to low mood; Wood -> liver, tendons; Fire -> heart, blood, warmth; Earth "
                "-> spleen/stomach, digestion, joints and bones), explaining WHY from the chart (an "
                "over-strong element over-controls another; a branch clash such as Sửu-Mùi or Thìn "
                "phá Sửu unsettles Earth). Then say which upcoming đại vận or run of years eases or "
                "aggravates it. The viewing year has its own section, so give it AT MOST one closing "
                "sentence here, phrased as pace and routine check-ups — never as a warning about "
                "accidents, blades, machinery or surgery. The body of this section must be the "
                "LIFELONG constitution: if it ends with not one sentence about the natal Tật Ách "
                "palace, or reads as a health report on the viewing year, the section has failed."
            )
        elif key == "tai_bach":
            aspect_note = (
                " For money specifically, read the Tài Bạch palace first — its major stars and their "
                "brightness, or, if it has none, the stars it borrows from the facing palace — then "
                "its trine with Mệnh and Quan Lộc (the tam hợp that governs earning), and Điền Trạch "
                "as the store of wealth. Say WHERE the money comes from (employment, business, "
                "profession, property, other people's capital), whether it accumulates or runs "
                "through, and what causes leakage — naming the Hóa Lộc / Lộc Tồn that feed it and the "
                "Hóa Kỵ, Không/Kiếp, Triệt/Tuần that drain it. Then name the đại vận and years when "
                "the period's own transformations land on the money palaces for better or worse."
            )
        elif key == "tong_quan":
            aspect_note = _TONG_QUAN_NOTE_EN
        else:
            aspect_note = (
                f" Read this aspect from the {_ASPECT_PALACE.get(key, '')} palace — its major stars "
                "and their brightness (or the borrowed ones if it has none), any Tuần/Triệt covering "
                "it, the transformations touching it, and only then the malefics and at most three "
                "minor stars; plus its facing palace and its trine."
                + _ASPECT_FOCUS_EN.get(key, "")
                + " Then identify the most favourable structural window for this aspect — the đại vận "
                "and the specific years within it when the governing stars are strongest — and the "
                "periods to be careful, always tied to the chart's stars and element balance."
            )
        instructions = (
            _BASE_PERSONA_EN
            + f" Give a DETAILED, in-depth reading of a SINGLE life aspect: {label}. "
            + "Structure it as several short paragraphs, each opening with a short lead-in phrase "
            + "(for example a timing window, an organ group, or a theme), so it is easy to scan. "
            + "Ground every statement in THIS chart's data: name the actual stars in the relevant "
            + "palace and its influences, the ngũ hành balance, the branch relationships, and the "
            + "đại vận timeline; give concrete age ranges, đại vận and calendar years where the chart "
            + "supports it."
            + aspect_note
            + _PLAIN_BODY_EN
            + " Write 6-12 sentences in natural English. Do not use JSON or Markdown headers; write plain "
            + "paragraphs separated by a single blank line (the closing block below is the one exception, "
            + "and is written line by line as specified). Do not break a paragraph mid-sentence or mid-thought. "
            + "Do not invent stars that are not in the chart."
            + _PLAIN_CLOSE_EN
        )
        user = f"CHART:\n{brief}\n\nASPECT TO INTERPRET IN DEPTH: {label}"
    else:
        label = dict(_ASPECTS)[key]
        if key == "suc_khoe":
            aspect_note = (
                " Riêng về sức khỏe, hãy BẮT ĐẦU từ cung Tật Ách nguyên cục — chính tinh và đúng độ "
                "sáng của nó (hoặc, nếu vô chính diệu, chính tinh mượn và mượn từ cung nào), Tuần/"
                "Triệt có đè lên cung không, rồi các sát tinh đóng tại đó, sau cùng mới tối đa ba "
                "phụ tinh. Nói rõ KIỂU hao tổn mà lá số hàm ý (đột ngột hay âm ỉ kéo dài; liên quan "
                "đến hệ cơ quan nào) và vì sao, căn cứ vào chính những sao đó. Sau đó phân tích cơ "
                "thể theo Ngũ Hành: với mỗi hành đang THỪA hoặc "
                "THIẾU trong lá số này, ứng vào các tạng phủ và xu hướng mà hành đó chủ quản (Kim -> "
                "phổi, đường hô hấp, da; Thủy -> thận, tuần hoàn, tay chân lạnh, huyết áp thấp và dễ "
                "trầm; Mộc -> gan, gân; Hỏa -> tim, huyết, sự ấm; Thổ -> tỳ vị, tiêu hóa, khớp và "
                "xương), và giải thích LÝ DO từ lá số (ví dụ một hành quá vượng thì khắc hành khác; "
                "một thế xung như Sửu-Mùi hay Thìn phá Sửu làm Thổ bất an). Sau đó nêu đại vận hoặc "
                "giai đoạn năm sắp tới giúp cải thiện hay làm nặng thêm. Năm xem đã có mục riêng, "
                "nên ở đây chỉ được nhắc TỐI ĐA MỘT câu ở cuối, diễn đạt thành lời khuyên về nhịp độ "
                "và việc kiểm tra định kỳ — tuyệt đối không cảnh báo tai nạn giao thông, dao kéo, "
                "máy móc hay phẫu thuật. Phần thân của mục này phải là thể trạng TRỌN ĐỜI: đọc xong "
                "mà không có câu nào về cung Tật Ách bản mệnh, hoặc cả mục chỉ nói về năm xem, thì "
                "mục này coi như hỏng."
            )
        elif key == "tai_bach":
            aspect_note = (
                " Riêng về tài chính, hãy luận trước hết cung Tài Bạch — chính tinh và độ sáng của "
                "chúng, hoặc nếu vô chính diệu thì các chính tinh mượn từ cung xung chiếu — rồi đến "
                "thế tam hợp Mệnh - Tài - Quan (thế kiếm tiền), và cung Điền Trạch với tư cách kho "
                "chứa của cải. Hãy nói rõ tiền ĐẾN TỪ ĐÂU (làm công, kinh doanh, nghề chuyên môn, "
                "bất động sản, vốn của người khác), tiền có tụ lại hay chảy qua tay, và cái gì làm "
                "hao — nêu đích danh Hóa Lộc / Lộc Tồn nuôi nó và Hóa Kỵ, Không/Kiếp, Triệt/Tuần "
                "làm thất thoát. Sau đó nêu các đại vận và năm mà tứ hóa CỦA CHÍNH VẬN ĐÓ rơi vào "
                "nhóm cung tài lộc, theo hướng tốt hoặc xấu."
            )
        elif key == "tong_quan":
            aspect_note = _TONG_QUAN_NOTE_VI
        else:
            aspect_note = (
                f" Hãy đọc khía cạnh này từ CUNG {_ASPECT_PALACE.get(key, '')} — chính tinh và độ "
                "sáng tại đó (hoặc chính tinh mượn nếu vô chính diệu), Tuần/Triệt đè lên cung, tứ "
                "hóa chạm vào cung, rồi mới đến sát tinh và tối đa ba phụ tinh; kèm cung xung chiếu "
                "và thế tam hợp của nó."
                + _ASPECT_FOCUS_VI.get(key, "")
                + " Sau đó chỉ ra giai đoạn thuận lợi nhất theo cấu trúc cho khía cạnh này — đại vận "
                "và các năm cụ thể trong đó khi các sao chủ về khía cạnh này hiển lộ mạnh nhất — và "
                "các giai đoạn cần thận trọng, luôn gắn với sao và ngũ hành của lá số."
            )
        instructions = (
            _BASE_PERSONA
            + f" Hãy luận giải CHI TIẾT, chuyên sâu MỘT khía cạnh duy nhất: {label}. "
            + "Trình bày thành vài đoạn ngắn, mỗi đoạn mở đầu bằng một cụm dẫn ngắn (ví dụ một mốc "
            + "thời gian, một nhóm tạng phủ, hay một chủ đề) để dễ đọc lướt. Mọi nhận định phải bám "
            + "vào dữ liệu CỦA lá số này: nêu đích danh các sao trong cung liên quan và cung ảnh "
            + "hưởng, thế ngũ hành, các quan hệ địa chi, và dòng đại vận; đưa ra khoảng tuổi, đại vận "
            + "và năm dương lịch cụ thể khi lá số cho phép."
            + aspect_note
            + _PLAIN_BODY_VI
            + " Viết 6-12 câu tiếng Việt tự nhiên. Không dùng JSON hay tiêu đề Markdown; chỉ các đoạn "
            + "văn thường cách nhau bằng một dòng trống (riêng khối kết luận nói dưới đây là ngoại lệ, "
            + "viết theo từng dòng đúng như quy định). Không cắt ngang một đoạn văn hoặc ý tưởng. Không bịa thêm sao không có trong lá số."
            + _PLAIN_CLOSE_VI
        )
        user = f"LÁ SỐ:\n{brief}\n\nKHÍA CẠNH CẦN LUẬN GIẢI SÂU: {label}"
    text = _respond_checked(
        instructions,
        user,
        _MAX_DETAIL_TOKENS,
        chart,
        timeout=_DETAIL_TIMEOUT_SECONDS,
        focus_layer=synthesis.LAYER_NATAL,
        lang=lang,
    )
    if not text.strip():
        raise LLMError(
            "Mô hình không trả về nội dung luận giải hợp lệ."
            if lang != "en"
            else "The model did not return a usable reading."
        )
    return text.strip()


# --- The one decade a reader can check ------------------------------------------------------------
#
# The đại vận overview used to restate the viewing year and the personality section, then close with a
# bare list of the eight periods — so the decade that has *just ended*, the only stretch the reader can
# hold against their own life and say "yes, that happened" or "no, it didn't", was left blank. A
# reading with nowhere to be checked cannot be corrected, by the reader or by us; that is the whole
# argument for this block, and it is why the just-finished period is singled out rather than left to
# compete with seven others for attention.
def _current_age(chart: dict) -> int | None:
    """The person's âm-age now: the viewing year's when the chart carries one, else from today."""
    view = chart.get("viewYear") or {}
    try:
        age = int(view.get("age"))
        if age > 0:
            return age
    except (TypeError, ValueError):
        pass
    try:
        return datetime.date.today().year - _birth_year(chart) + 1
    except (KeyError, TypeError, ValueError):
        return None


# --- The overview is an arc, not a second pass over the seven aspects -----------------------------
#
# The app owner reported the overview reading like a compressed re-run of the aspect sections: each
# period broken down into work, money, health, family and relationships — the same seven headings the
# reader has already read above, only shallower. The other half of the same report: it kept settling
# on a single calendar year (the viewing year, 2026) and analysing it, when the viewing year has its
# own section and each period has a year-by-year detail behind its own button.
#
# So the overview is scoped from both ends. It may not be organised by life aspect at all, and it
# *does* travel through the years — but only as runs of years inside a period ("khoảng 2031-2034"),
# never one year at a time and never dwelling on any single year. The earlier prompt banned years
# outright, which is why the overview had nothing left to say about timing and drifted into aspects
# to fill the space; naming stretches of years is what replaces that.
_DAI_VAN_SCOPE_VI = (
    "KHÔNG CHIA THEO KHÍA CẠNH ĐỜI SỐNG: tuyệt đối không bẻ một đại vận thành các mảng công việc / "
    "sự nghiệp, tài chính / thu nhập, sức khỏe, tình cảm / hôn nhân, gia đình / con cái, bạn bè — "
    "bảy khía cạnh đó đã có mục luận riêng ở phía trên, nhắc lại ở đây chỉ là trùng lặp và làm loãng "
    "bản luận. Không mở câu bằng 'về công việc...', 'về sức khỏe...', 'về tài chính...' và không "
    "điểm danh lần lượt các mảng ấy trong từng vận. Ở mục này chỉ trả lời: vận ấy là CHẶNG GÌ trong "
    "cả cuộc đời, mạnh hay chùng so với các vận khác, và nó giao sang vận kế tiếp ở chỗ nào. "
    "ĐI QUA CÁC NĂM Ở MỨC TỔNG QUAN: trong mỗi đại vận hãy chỉ ra CHẶNG NĂM mà nhịp đổi — đầu vận, "
    "giữa vận, cuối vận, hay một khúc vài năm — và ghi bằng KHOẢNG năm dương lịch (ví dụ 'khoảng "
    "2031-2034'), để người xem thấy được dòng thời gian. Nhưng KHÔNG luận từng năm một, không liệt "
    "kê năm, và KHÔNG lấy MỘT năm đơn lẻ làm trọng tâm — kể cả năm xem: một năm cụ thể nhiều nhất "
    "chỉ được nhắc thoáng qua trong một mệnh đề, và cả bài không được xoay quanh một năm nào. Năm "
    "xem đã có mục riêng, còn chi tiết từng năm đã có phần luận giải chi tiết của từng đại vận. "
    "LỚP BÁT TỰ CỦA CHẶNG ĐÓ LÀ PHẦN BẮT BUỘC, KHÔNG ĐƯỢC BỎ TRẮNG: với mỗi đại vận đã gọi tên, phải "
    "có ÍT NHẤT MỘT câu đọc TRỤ ĐẠI VẬN BÁT TỰ phủ lên quãng ấy — gọi đủ can chi của trụ, quy can và "
    "chi ra THẬP THẦN so với nhật chủ, và xét chi của trụ có xung/hợp/hình với các chi trong tứ trụ "
    "hay không (đây là nửa số sự kiện của lớp này, không được bỏ). Khi làm việc đó phải ghi rõ mốc "
    "tuổi RIÊNG của vận Bát Tự, không được mượn mốc tuổi của đại vận Tử Vi. "
)

_DAI_VAN_SCOPE_EN = (
    "DO NOT ORGANISE THIS BY LIFE ASPECT: never break a period down into work / career, money / "
    "income, health, love / marriage, family / children or friends — those seven aspects each have "
    "their own section above, so repeating them here is pure duplication. Do not open clauses with "
    "'as for work...', 'health-wise...', 'financially...', and do not run through those areas period "
    "by period. Answer only this: what STRETCH of the life each period is, strong or slack against "
    "the others, and where it hands over to the next. "
    "TRAVEL THE YEARS AT OVERVIEW LEVEL: inside each period name the RUN OF YEARS where the tempo "
    "changes — its opening years, its middle, its close, or a few-year stretch — written as a span "
    "of civil years (e.g. 'around 2031-2034'), so the reader can see the timeline. But never read "
    "year by year, never list years, and never centre on ONE year — the viewing year included: a "
    "single year may appear in a passing clause at most, and the piece must not revolve around any "
    "one year. The viewing year has its own section, and each period's year-by-year detail has its "
    "own reading. "
    "THE BÁT TỰ LAYER OF THAT STRETCH IS REQUIRED, NEVER LEFT BLANK: for every period you name, give "
    "AT LEAST ONE sentence reading the BÁT TỰ LUCK PILLAR covering it — name the full pillar (stem "
    "and branch), translate both into TEN GODS against the day master, and weigh whether the "
    "pillar's branch clashes with or combines with the branches of the four pillars (that is half "
    "the events at this layer). When you do, use the Bát Tự pillar's OWN age band; never borrow the "
    "Tử Vi period's ages. "
)


# --- The đại vận section's second layer: saying it in one sustained picture -----------------------
#
# The app owner sent a reading of her own decades that she wants this section to sound like, and what
# made it land was not more accuracy — it was that every technical fact had been turned into one
# physical picture and then held for a whole life. A tree with firm roots and no water; a knife that
# arrives in some decades and not others; fire she makes herself to soften the knife, which works and
# burns her to do it. Ten sentences of that and a reader who has never opened a Tử Vi book knows
# exactly what forty years felt like.
#
# The technical argument is not dropped — it is what makes the reading credible, and it is the only
# part a reader can check. But it is unfeelable on its own, which is why the owner's note is precise
# about the ratio: keep the terminology, keep it SHORT, and always follow it with the plain retelling.
# So the section is two layers in a fixed order, and the layers are not interchangeable.
#
# Two rules are what make the picture work rather than decorate:
#
# * **It is derived from the chart, not chosen.** The day-master stem is the thing that grows; the
#   other four elements are what feeds it, cuts it, dries it and grounds it, following sinh khắc.
#   A wood day master genuinely is a tree that needs water and fears metal — which is why the sample
#   reads as a translation of the chart rather than a metaphor draped over it. The mapping is spelled
#   out for all five day masters so it holds on any chart, not just the one it came from.
# * **One picture, held to the end.** Asked to be vivid, a model swaps images every paragraph — a
#   tree, then a boat, then a mountain — and that destroys the only thing the reader gained, which is
#   continuity. The decades change what happens to the same object, never the object.
#
# The narrative may not introduce anything the technical pass did not argue, for exactly the reason
# the "Nói gọn" block may not: an easier sentence is still a claim, and an unsourced claim in plain
# words is the most persuasive kind of wrong.
DAI_VAN_STORY_LABEL_VI = "Nói bằng hình ảnh"
DAI_VAN_STORY_LABEL_EN = "In plain images"

_DAI_VAN_STORY_CORE_VI = (
    " HAI LỚP, ĐÚNG THỨ TỰ NÀY. Phần luận kĩ thuật ở trên là để tạo độ tin cậy cho người đọc, nhưng "
    "nó khó cảm, nên phải NGẮN — vừa đủ nêu chứng cứ rồi dừng, không kéo dài, không tăng thêm thuật "
    "ngữ. Sau đó BẮT BUỘC phải có phần diễn giải dễ hiểu, kể như một câu chuyện, để người đọc thấm "
    "được. Thiếu phần này thì bản luận coi như chưa xong. "
    f"Viết một dòng riêng đúng bằng '{DAI_VAN_STORY_LABEL_VI}:' rồi mới viết phần đó. "
    "MỘT HÌNH ẢNH DUY NHẤT, RÚT RA TỪ CHÍNH LÁ SỐ — không được bịa một ẩn dụ tùy hứng. Lấy NHẬT CHỦ "
    "(can của trụ NGÀY trong tứ trụ đã ghi trong dữ liệu) làm vật chính, bốn hành còn lại là những "
    "gì tác động lên nó theo quan hệ sinh khắc: "
    "nhật chủ Mộc → một cái cây (nước tưới = Thủy, đất bám rễ = Thổ, con dao chặt vào = Kim, nắng "
    "và ngọn lửa cây tự đốt lên để chống dao = Hỏa); "
    "nhật chủ Hỏa → một ngọn lửa hay ngọn đèn (củi = Mộc, tro phủ làm lụi dần = Thổ, nước dội vào = "
    "Thủy, thứ mà lửa phải nung cho thành hình = Kim); "
    "nhật chủ Thổ → một thửa đất (nắng hun = Hỏa, nước tưới nhưng cũng là lũ xói = Thủy, rễ cây rút "
    "màu = Mộc, quặng nằm dưới phải đào lên = Kim); "
    "nhật chủ Kim → một lưỡi thép chưa mài (quặng vùi = Thổ, lò nung = Hỏa, nước tôi cho sáng = "
    "Thủy, việc phải chặt = Mộc); "
    "nhật chủ Thủy → một dòng nước (mạch nguồn = Kim, bờ chặn và làm đục = Thổ, cây hút cạn = Mộc, "
    "nắng làm khô = Hỏa). "
    "Hành nào lá số THIẾU thì trong truyện là thứ 'bạn không có', hành nào THỪA là thứ 'quá nhiều' "
    "— nhưng KHÔNG ĐƯỢC ĐỌC THẲNG TỪ BẢNG ĐẾM. Lớp hình ảnh chỉ được đọc từ LỚP THẬP THẦN, TRẠNG "
    "THÁI NHẬT CHỦ và các KHÓA ĐỌC BẮT BUỘC ghi trong dữ liệu. Một hành bằng 0 là thiếu ĐÚNG QUAN "
    "HỆ ĐÓ chứ không phải thiếu một năng lực chung: không có Ấn nghĩa là không có mạch nước từ trên "
    "nguồn chảy xuống, không có ai truyền lại, không có sẵn chỗ dựa — TUYỆT ĐỐI không được viết "
    "thành 'bạn không có sức tự hồi lại' hay 'không có gì để tự phục hồi'. Nếu dữ liệu ghi nhật chủ "
    "THÔNG CĂN thì trong truyện phải nói rõ vật ấy hồi lại BẰNG GỐC của chính nó, không bằng nước "
    "mưa. Nếu bạn CÓ NÓI tới sức tự thân (nhiều thân cùng loài quanh gốc) thì ngay trong cùng đoạn "
    "phải có cả vế thứ hai — phần đất và phần nắng luôn phải chia cho rõ — vì hai vế đến từ cùng "
    "một dữ kiện; nhưng chỉ nói MỘT LẦN trong cả khối, không lặp lại ở từng chặng. "
    "TÔNG VÀ ĐỘNG TỪ: vẽ đúng bức tranh mà dữ liệu cho, không vẽ một vật sắp cạn nếu gốc nó chắc. "
    "Khi nhật chủ có gốc chắc, ÍT NHẤT MỘT NỬA số câu kết đoạn phải dùng động từ BỔ SUNG (tự đào "
    "lấy mạch, mở thêm đường dẫn nước, trồng thêm, nối thêm, chủ động tạo nguồn), chứ không được "
    "gần như toàn bộ là động từ HẠN CHẾ (tỉa bớt, bỏ bớt, đừng ôm, thu lại, bớt tranh phần nắng). "
    "Riêng những chặng mà phần kĩ thuật ở trên gọi là thuận nhất hoặc sáng nhất về cấu trúc thì "
    "TUYỆT ĐỐI không được kết bằng một câu tỉa bớt. "
    "Giữ NGUYÊN "
    "một hình ảnh đó từ đầu đến cuối: các giai đoạn chỉ thay đổi chuyện xảy ra với vật ấy, không "
    "được đổi sang vật khác giữa chừng. "
    "CÁCH VIẾT: câu ngắn, mỗi câu một ý, xuống dòng nhiều, gọi người xem là 'bạn', nói thẳng và "
    "bình thản, không văn hoa. TUYỆT ĐỐI KHÔNG dùng thuật ngữ trong phần này: không tên sao, không "
    "tên cung, không Tuần/Triệt, không Lộc/Quyền/Khoa/Kỵ, không miếu/vượng/đắc/bình/hãm, không tam "
    "hợp/xung chiếu/cách cục, không nói 'đại vận' hay 'lưu niên', và không gọi thẳng tên hành (Kim, "
    "Mộc, Thủy, Hỏa, Thổ) — chỉ còn hình ảnh và đời sống thật. Mốc thời gian ghi bằng TUỔI hoặc NĂM "
    "DƯƠNG LỊCH. Chỉ được kể lại những gì phần kĩ thuật ở trên đã luận: đây là dịch lại cho dễ "
    "hiểu, không phải luận thêm; không thêm chứng cứ mới, không dọa, không hứa hão. "
)

_DAI_VAN_STORY_CORE_EN = (
    " TWO LAYERS, IN THIS ORDER. The technical reading above is what earns the reader's trust, but "
    "it is hard to feel, so keep it SHORT — enough to show the evidence, then stop; no padding and "
    "no extra jargon. It MUST then be followed by a plain retelling, written as a story, so the "
    "reader can actually absorb it. Without that part the reading is unfinished. "
    f"Write a line of its own reading exactly '{DAI_VAN_STORY_LABEL_EN}:' before that part. "
    "ONE SINGLE PICTURE, DRAWN FROM THE CHART ITSELF — never an arbitrary metaphor. Take the DAY "
    "MASTER (the stem of the DAY pillar given in the chart data) as the thing in the picture, and "
    "the other four elements as what acts on it through the generating/controlling cycle: "
    "a Wood day master → a tree (water = Thủy, soil to root in = Thổ, the blade cutting at it = "
    "Kim, the sun and the fire it makes itself to blunt that blade = Hỏa); "
    "a Fire day master → a flame or lamp (firewood = Mộc, ash smothering it = Thổ, water thrown on "
    "it = Thủy, the thing it must forge = Kim); "
    "an Earth day master → a field (baking sun = Hỏa, water that irrigates and also floods = Thủy, "
    "roots draining it = Mộc, ore beneath that must be dug out = Kim); "
    "a Metal day master → an unhoned blade (ore burying it = Thổ, the furnace = Hỏa, the water that "
    "tempers and brightens it = Thủy, the work it must cut = Mộc); "
    "a Water day master → a stream (its source = Kim, banks that hem and muddy it = Thổ, trees "
    "drinking it = Mộc, sun drying it = Hỏa). "
    "An element the chart LACKS is the thing 'you do not have' in the story; one in EXCESS is the "
    "thing there is 'too much of' — but NEVER READ THAT STRAIGHT OFF THE TALLY. The picture layer "
    "may read only from the TEN GODS layer, the DAY MASTER STATE and the mandatory reading locks "
    "given in the data. An element at 0 means exactly THAT RELATION is missing, not some general "
    "capacity: no Ấn means no water coming down from an upstream source, nobody handing anything "
    "down, no ready-made support — it must NEVER become 'you have no way to restore yourself'. If "
    "the data says the day master is ROOTED, the story must say the thing recovers THROUGH ITS OWN "
    "ROOT rather than through rain. If you DO speak of self-reliance (many trunks of the same "
    "species around the base), the same passage must carry the second half too — the soil and the "
    "light always have to be divided explicitly — because both halves come from one fact; say it "
    "ONCE in the whole block, never once per stretch. "
    "TONE AND VERBS: paint the picture the data actually gives; do not paint something about to run "
    "dry when its root is firm. When the day master is firmly rooted, AT LEAST HALF the closing "
    "verbs must be ADDITIVE (dig your own channel, open another line of supply, plant more, connect "
    "more, build the source deliberately) rather than almost all LIMITING (prune, drop, do not take "
    "on, pull back, stop competing for the light). In the stretches the technical layer itself "
    "calls the most favourable or structurally brightest, NEVER close on a pruning sentence. "
    "HOLD THAT ONE PICTURE to the end: the decades change what happens to the "
    "same object, never the object itself. "
    "HOW TO WRITE IT: short sentences, one idea each, broken across many lines; address the reader "
    "as 'you'; plain and level, never ornate. Use NO terminology at all here: no star names, no "
    "palace names, no Tuần/Triệt, no Lộc/Quyền/Khoa/Kỵ, no brightness grades, no trines or facing "
    "palaces or cách cục, do not say 'major period' or 'annual', and do not name the elements "
    "outright (metal, wood, water, fire, earth) — only the image and real life. Place things in "
    "time with AGES or CALENDAR YEARS. Retell only what the technical layer argued: this is a "
    "translation, not more interpretation — no new evidence, no alarm, no empty promises. "
)

_DAI_VAN_STORY_OVERVIEW_VI = (
    f"Trong khối '{DAI_VAN_STORY_LABEL_VI}' hãy viết theo đúng ba phần sau. "
    "(a) 3-5 dòng rất ngắn dựng hình ảnh: bạn là gì, cái gì bạn sẵn có, cái gì bạn không có (nói "
    "đúng thứ quan hệ bị thiếu theo lớp thập thần, không nói thành thiếu một năng lực chung), sức "
    "của bạn thực ra đến từ đâu (gốc của chính bạn hay nguồn được truyền lại — đọc ở trạng thái "
    "nhật chủ), cái gì đè lên bạn, và xưa nay bạn chống đỡ bằng cách nào. "
    "(b) Mỗi đại vận một khối nhỏ, mở bằng một dòng riêng đúng dạng '<tuổi đầu> đến <tuổi cuối> "
    "tuổi — <tên chặng>', trong đó tên chặng là một hình ảnh ngắn (ví dụ kiểu 'Cây non, nắng "
    "nhiều'), rồi 2-4 dòng rất ngắn kể mười năm đó trong cùng một hình ảnh: cái gì xuất hiện, cái "
    "gì mất đi, bạn phải trả bằng gì, và nếu trong vận có một quãng vài năm đổi nhịp thì ghi rõ "
    "quãng năm dương lịch đó. "
    "(c) Kết bằng một dòng riêng đúng bằng 'Nếu chỉ nhớ ba câu:' rồi ĐÚNG BA dòng, mỗi dòng một "
    "câu chốt cho cả cuộc đời, trong đó phải có một dòng nói rõ mốc chuyển lớn nhất rơi vào tuổi "
    "nào hoặc năm nào. "
)

_DAI_VAN_STORY_OVERVIEW_EN = (
    f"Inside the '{DAI_VAN_STORY_LABEL_EN}' block, write these three parts in order. "
    "(a) 3-5 very short lines setting the picture: what you are, what you already have, what you do "
    "not have (name the exact relation that is missing, per the ten gods layer — never turn it into "
    "a missing general capacity), where your strength actually comes from (your own root, or "
    "something handed down — read it from the day master state), what presses on you, and how "
    "you have coped so far. "
    "(b) One small block per major period, opening with a line of its own in exactly the form "
    "'<first age> to <last age> — <name of the stretch>', where the name is a short image (in the "
    "manner of 'A young tree, plenty of sun'), then 2-4 very short lines telling that decade in the "
    "same picture: what arrives, what disappears, what it costs you, and — if a run of years inside "
    "it changes the tempo — that span of calendar years. "
    "(c) Close with a line of its own reading exactly 'If you remember only three things:' and then "
    "EXACTLY THREE lines, one sentence each, summing up the whole life, one of which must say which "
    "age or year holds the single biggest turn. "
)

_DAI_VAN_STORY_DETAIL_VI = (
    f"phần cuối cùng: một dòng riêng đúng bằng '{DAI_VAN_STORY_LABEL_VI}:' rồi 5-9 dòng rất ngắn kể "
    "riêng mười năm này trong một hình ảnh duy nhất — đầu vận có gì, giữa vận đổi ở chỗ nào, cuối "
    "vận còn lại gì, mười năm này cho bạn thêm cái gì, lấy đi cái gì, và bạn phải tự bù bằng cái "
    "gì. Câu chốt của khối này phải là một việc CHỦ ĐỘNG LÀM THÊM nếu mười năm này thuận theo cấu "
    "trúc, chỉ dùng câu tỉa bớt khi chính phần kĩ thuật ở trên đã luận là phải bớt. "
    "Năm nào hoặc quãng vài năm nào là bản lề thì gọi thẳng bằng năm dương lịch. "
)

_DAI_VAN_STORY_DETAIL_EN = (
    f"a final part: a line of its own reading exactly '{DAI_VAN_STORY_LABEL_EN}:' and then 5-9 very "
    "short lines telling this decade alone through one single picture — what stands there at its "
    "start, where it turns in the middle, what is left at its close, what these ten years add, what "
    "they take, and what you have to make up yourself. If the decade is structurally favourable, "
    "its closing line must be something to ACTIVELY ADD; use a pruning line only where the "
    "technical layer above actually argued for cutting back. Name the hinge year, or run of years, "
    "as calendar years. "
)


def _verifiable_period_note(
    chart: dict, just_finished: dict | None, running: dict | None
) -> tuple[str, str]:
    """The Vietnamese and English instruction naming the just-finished and current periods."""
    if not just_finished and not running:
        return "", ""
    birth_year = _birth_year(chart)

    def span(p: dict) -> tuple[int, int, int, int]:
        start, end = int(p["startAge"]), int(p["endAge"])
        return start, end, birth_year + start - 1, birth_year + end - 1

    vi_parts: list[str] = []
    en_parts: list[str] = []
    if just_finished:
        start, end, y0, y1 = span(just_finished)
        vi_parts.append(
            f"ĐẠI VẬN VỪA KẾT THÚC là Đại vận {just_finished['index']} ({start}-{end} tuổi, "
            f"{y0}-{y1}), cung {just_finished['palace']} tại {just_finished['branchName']}. Đây là "
            "chỗ DUY NHẤT người xem đối chiếu được với đời thật, nên nó phải có RIÊNG một đoạn — "
            "không được gộp vào một câu hay bỏ trắng. Trong đoạn đó hãy nêu 2-3 nhận định CỤ THỂ "
            "về mười năm đó (chặng ấy dựng lên cái gì và bỏ lại cái gì, nhịp mạnh lên hay chùng "
            "xuống vào khoảng năm nào, mốc chuyển lớn nhất của mười năm nằm ở quãng nào), đủ cụ thể "
            "để người xem gật hoặc lắc đầu, và mỗi nhận định phải truy được về "
            "cung theo vận, chính tinh của cung đó và tứ hóa CỦA CHÍNH VẬN ẤY. Một bản luận không "
            "chừa chỗ kiểm chứng thì không bao giờ tự sửa được."
        )
        en_parts.append(
            f"THE PERIOD THAT HAS JUST ENDED is major period {just_finished['index']} (ages "
            f"{start}-{end}, {y0}-{y1}), palace {just_finished['palace']} at "
            f"{just_finished['branchName']}. It is the ONLY stretch the reader can hold against "
            "their actual life, so give it a paragraph OF ITS OWN — never one clause, never "
            "nothing. Make 2-3 CONCRETE claims about that decade (what the stretch built and what "
            "it left behind, around which run of years the tempo lifted or slackened, where the "
            "decade's biggest turn falls), specific enough that the reader "
            "can agree or disagree, each traceable to the rotated period palace, its major stars "
            "and THAT period's own transformations. A reading that leaves nowhere to be checked can "
            "never correct itself."
        )
    if running:
        start, end, y0, y1 = span(running)
        vi_parts.append(
            f"ĐẠI VẬN ĐANG ĐI là Đại vận {running['index']} ({start}-{end} tuổi, {y0}-{y1}), cung "
            f"{running['palace']} tại {running['branchName']}: nói rõ vận này nối tiếp vận trước ở "
            "chỗ nào — cái gì được mang sang, cái gì đổi — và chủ đề của quãng còn lại. Không luận "
            "năm xem ở đây; năm xem đã có mục riêng."
        )
        en_parts.append(
            f"THE PERIOD NOW RUNNING is major period {running['index']} (ages {start}-{end}, "
            f"{y0}-{y1}), palace {running['palace']} at {running['branchName']}: say how it follows "
            "on from the previous one — what carries over, what changes — and the theme of the "
            "years left in it. Do not read the viewing year here; it has its own section."
        )
    return " " + " ".join(vi_parts) + " ", " " + " ".join(en_parts) + " "


def _provenance_rule_vi(chart: dict) -> str:
    """The rule that turns each year line's provenance tag into something the model must obey.

    The tags themselves are engine vocabulary and `synthesis.strip_internal_ids` scrubs them out of
    the prose, so the reader never meets them — which is the point: the constraint reaches the
    writing, the jargon does not.
    """
    summary = provenance.scope_summary(chart, _DAI_VAN_AGE_LIMIT)
    full = ", ".join(str(y) for y in summary["fullYears"]) or "không có năm nào"
    return (
        "PHẠM VI DỮ LIỆU CỦA TỪNG NĂM (bắt buộc): mỗi dòng năm ở trên có một mã trong ngoặc vuông "
        "cho biết kết luận về năm đó được dựng từ lớp dữ liệu nào. "
        f"{provenance.FULL_ANNUAL_TUVI} = đã an đủ lưu niên (chỉ: {full}). "
        f"{provenance.PARTIAL_ANNUAL} = chỉ có can chi năm và cung hạn của năm trên bàn đại vận, "
        "CHƯA an lưu tứ hóa và chưa có lưu Mệnh riêng. "
        f"{provenance.DECADE_CONTEXT} = kết luận của bàn đại vận, không phải của năm. "
        f"{provenance.BAZI_YEAR} = chỉ đối chiếu can chi năm với tứ trụ. "
        "TUYỆT ĐỐI KHÔNG NÂNG CẤP: một năm không phải FULL thì không được viết như một lá lưu niên "
        "đầy đủ — không nói 'lưu Mệnh năm đó', không gán tứ hóa lưu niên cho nó, không xếp hạng "
        "năm nào tốt nhất / xấu nhất trong vận, và không kết luận chắc chắn về sự kiện của năm đó. "
        "Có nhiều dữ kiện đại vận và Bát Tự cộng lại VẪN KHÔNG thành lưu niên; thiếu vẫn là thiếu. "
        "Với năm không phải FULL, hãy viết tự nhiên về xu hướng và, khi cần, ghi nhẹ một lần rằng "
        "đang xét trong bối cảnh đại vận và Bát Tự của năm. Không in các mã trong ngoặc vuông ra "
        "bản luận — đó là từ vựng nội bộ."
    )


def _dai_van_period_lines(
    chart: dict, only: list[int] | None = None
) -> tuple[str, dict | None, dict | None]:
    """The token table for the đại vận the overview is about, plus which one just ended / is running.

    ``only`` restricts the *table* to a subset of period indexes — used by the part-at-a-time
    overview (:func:`interpret_dai_van_part`), where each call writes about two decades and must not
    be handed the other six to wander into. ``just_finished``/``running`` are still reported for
    whatever the caller was given, so the paragraph the reader can actually check against their own
    life is required exactly once, on the part that covers it.
    """
    periods = _eligible_dai_van(chart)
    if not periods:
        raise LLMError("Không có đại vận nào để luận giải.")
    birth_year = _birth_year(chart)
    age_now = _current_age(chart)
    lines = []
    just_finished: dict | None = None
    running: dict | None = None
    wanted = None if only is None else {int(i) for i in only}
    for p in periods:
        end_age = int(p["endAge"])
        start_age = int(p["startAge"])
        y0 = birth_year + start_age - 1
        y1 = birth_year + end_age - 1
        twins = [i for i in (p.get("sameTuHoaAs") or []) if _is_readable_index(periods, i)]
        twin_note = (
            " [TRÙNG TỨ HÓA với vận "
            + ", ".join(
                f"{t['index']} ({t['startAge']}-{t['endAge']} tuổi, can {t.get('can', '?')})"
                for t in (p.get("sameTuHoaAsDetail") or [])
                if _is_readable_index(periods, t.get("index", -1))
            )
            + "]"
            if twins
            else ""
        )
        # The natal comparison, per period, so the "this decade doubles the chart" sentence can only
        # be written where it is true. Stated on every line rather than only the matching ones,
        # because a missing statement is what the model fills in.
        stem_note = (
            f" [LỚP TỬ VI: can cung vận {p.get('can', '?')} TRÙNG can sinh {p.get('natalCan', '')}]"
            if p.get("sameStemAsNatal")
            else f" [LỚP TỬ VI: can cung vận {p.get('can', '?')} khác can sinh "
            f"{p.get('natalCan', '')} — bộ tứ hóa riêng]"
        )
        # Where the reader stands in the run. Without it every period reads as an equal abstraction,
        # and the one decade they can actually check against their own life gets no more attention
        # than a decade forty years out.
        if age_now is None:
            status = ""
        elif end_age < age_now:
            status = " [ĐÃ QUA]"
            if just_finished is None or end_age > int(just_finished["endAge"]):
                just_finished = p
        elif start_age <= age_now <= end_age:
            status = f" [ĐANG ĐI — hiện {age_now} tuổi, còn {end_age - age_now + 1} năm]"
            running = p
        else:
            status = " [SẮP TỚI]"
        if wanted is not None and int(p["index"]) not in wanted:
            continue
        lines.append(
            f"- Đại vận {p['index']} ({p['startAge']}-{end_age} tuổi, khoảng {y0}-{y1}){status}, "
            f"cung {p['palace']} tại {p['branchName']} (can cung Tử Vi {p.get('can', '?')} — Ngũ Hổ "
            f"Độn, chỉ dùng lấy tứ hóa): "
            f"{', '.join(p['stars']) or 'vô chính diệu, mượn ' + (', '.join(p.get('borrowedStars') or []) or 'đối cung')}"
            f" — tứ hóa vận: {_hoa_text(p.get('tuHoa'), period_branch_known=True)}{twin_note}{stem_note}"
            f"{_bazi_overlap_text(chart, start_age, end_age)}"
        )
    if wanted is not None:
        # The check-me-against-my-life paragraph belongs to the part that actually covers that
        # decade. Asked for on a part that does not, it would be a paragraph about a period whose
        # facts were withheld — the exact shape of an invented reading.
        if just_finished is not None and int(just_finished["index"]) not in wanted:
            just_finished = None
        if running is not None and int(running["index"]) not in wanted:
            running = None
    return "\n".join(lines), just_finished, running


def interpret_dai_van(chart: dict, lang: str = "vi") -> str:
    """A concise **overview** of the whole major-period arc, up to the age limit.

    This is deliberately a summary, not a year-by-year list: the year-by-year detail lives behind a
    per-period button and is produced by :func:`interpret_dai_van_detail`. Keeping the overview short
    lets the reader see the shape of the life first, then drill into any one đại vận.

    One call for the whole run. The panel asks for :func:`dai_van_overview_parts` instead, so the
    first decade appears within seconds; this whole-section form remains for the batch warmers and
    as the client's fallback when the part route is unavailable.
    """
    lang = _norm_lang(lang)
    # The overview spans every đại vận, so the token table covers all of them. No single focus layer
    # is imposed here — the section moves between the natal board and each decade by design — but
    # every palace it names still has to wear that layer's label, which the validator enforces.
    brief = _brief_for(chart, lang, all_periods=True, lock_scope=("bazi",))
    try:
        periods_text, just_finished, running = _dai_van_period_lines(chart)
    except LLMError:
        raise LLMError(
            "Không có đại vận nào để luận giải." if lang != "en" else "No major periods to interpret."
        ) from None
    check_vi, check_en = _verifiable_period_note(chart, just_finished, running)
    if lang == "en":
        instructions = (
            _BASE_PERSONA_EN
            + " Write a concise OVERVIEW of the whole run of major periods (đại vận) listed below. "
            + "Open with a SHORT technical pass — 2-3 short paragraphs, no more — describing the "
            + "overall arc of the life across the decades: which periods look strongest and which "
            + "hardest and why (grounded in the "
            + "palaces, stars, tứ hóa and the five-element balance), and the through-line of advice. "
            + "That technical pass is capped at about 400-500 words in "
            + "total, the required paragraph on the just-finished period included: when it is "
            + "done, move straight to the plain-image block below — do not keep going. Do not open "
            + "with a portrait of the person and never tour the chart palace by palace; start from "
            + "the periods themselves. "
            + "This section is about MOVEMENT and TIMING only: it must not restate the personality or "
            + "career sections, must not re-describe who this person is, and every claim must be tied "
            + "to a named period and the palace it rotates onto. Say where the turns are — which "
            + "period hands over to which, and what changes at the handover. "
            + "ONE PARAGRAPH PER MAJOR PERIOD, WITH A LINE BREAK BETWEEN THEM: when you move to a "
            + "different đại vận, START A NEW PARAGRAPH opening in exactly the form 'Đại vận "
            + "<number> · <first age>–<last age> tuổi (<first year>–<last year>): ' before the "
            + "content. Never cover two periods in one paragraph and never write the technical pass "
            + "as one unbroken block. "
            + _DAI_VAN_SCOPE_EN
            + check_en
            + "Do NOT end on a bare list of the periods — a list is not a reading; every period "
            + "you name must come with what it does. No JSON, no headings, no bullet list."
            + _DAI_VAN_STORY_CORE_EN
            + _DAI_VAN_STORY_OVERVIEW_EN
        )
    else:
        instructions = (
            _BASE_PERSONA
            + " Hãy viết phần TỔNG QUAN ngắn gọn cho chuỗi đại vận được liệt kê dưới đây. "
            + "Mở đầu bằng phần luận kĩ thuật NGẮN — chỉ 2-3 đoạn văn ngắn — mô tả cung đường chung "
            + "của cuộc đời qua các đại vận: những "
            + "giai đoạn mạnh nhất và khó khăn nhất, vì sao (dựa trên cung, chính tinh, tứ hóa và cân "
            + "bằng ngũ hành), cùng mạch lời khuyên xuyên suốt. Phần kĩ thuật này khoảng 400-500 chữ, "
            + "tính cả đoạn bắt buộc dành cho đại vận vừa kết thúc: viết "
            + "xong là chuyển thẳng sang khối hình ảnh ở dưới, không viết "
            + "thêm. Không mở đầu bằng chân dung con người và không đi lần lượt từng cung của lá số "
            + "— bắt đầu ngay từ các đại vận. Mục này CHỈ nói về SỰ CHUYỂN ĐỘNG và "
            + "THỜI ĐIỂM: không được kể lại mục tính cách hay mục công việc, không mô tả lại con người "
            + "này là ai, và mọi nhận định phải gắn với một đại vận cụ thể cùng cung mà vận đó xoay "
            + "tới. Hãy nói rõ các mốc chuyển: vận nào giao sang vận nào, và cái gì đổi ở chỗ giao đó. "
            # A wall of prose covering eight decades is unreadable on a phone, and the reader said so:
            # each đại vận must start on its own line with its own label, so the section can be
            # skimmed decade by decade instead of read end to end to find one of them.
            + "MỖI ĐẠI VẬN MỘT ĐOẠN RIÊNG, XUỐNG DÒNG GIỮA CÁC ĐOẠN: khi chuyển sang nói về một đại "
            + "vận khác thì phải XUỐNG DÒNG và mở đoạn mới bằng đúng dạng 'Đại vận <số> · <tuổi "
            + "đầu>–<tuổi cuối> tuổi (<năm đầu>–<năm cuối>): ' rồi mới tới nội dung. Không gộp hai "
            + "đại vận vào cùng một đoạn và không viết cả phần kĩ thuật thành một khối liền. "
            + _DAI_VAN_SCOPE_VI
            + check_vi
            + "KHÔNG được kết bằng một danh sách trơ các đại vận — liệt kê không phải là luận; vận nào "
            + "đã gọi tên thì phải kèm việc nó làm. Không dùng JSON, không thêm tiêu đề, không "
            + "gạch đầu dòng."
            + _DAI_VAN_STORY_CORE_VI
            + _DAI_VAN_STORY_OVERVIEW_VI
        )
    return _respond_checked(
        instructions,
        brief + "\n\nCác đại vận:\n" + periods_text,
        _MAX_DAI_VAN_TOKENS,
        chart,
        timeout=_DAI_VAN_TIMEOUT_SECONDS,
        lang=lang,
    )


# --- The overview, a decade at a time ------------------------------------------------------------
#
# The whole overview is one 60-150s answer covering eight decades and then retelling all of them as
# a picture, and until it landed the reader had a spinner and nothing else — the app owner's words
# were "chờ load hết từ đại vận 1 đến 7 thì mới hiện ra một thể". Nothing about the reading needs to
# arrive together: each decade is its own paragraph, and the picture is its own block behind its own
# label. So the section is generated in parts and each part is rendered the moment it lands, exactly
# as the aspect summaries already are (:func:`interpret_aspects_subset`).
#
# Every part reads the SAME full brief — all eight decades, every fact — and is only told which of
# them to write about, so a paragraph is argued from what the whole-section call would have seen.
# What changes is when the reader sees it: the first two decades are on screen in ~20s instead of
# ~120s, and a part that fails costs its own two paragraphs and offers its own retry instead of
# taking the section down.
#
# Two decades per part is the deliberate trade. One period per call would show đại vận 1 soonest but
# multiplies a large brief by eight; four would barely beat the single call. Two puts the first
# paragraphs up almost immediately and keeps the section to five calls.
DAI_VAN_OVERVIEW_CHUNK = 2

#: The part id of the plain-image block, which is written last and retells what the others argued.
DAI_VAN_STORY_PART = "story"


def dai_van_overview_parts(chart: dict) -> list[dict]:
    """How the đại vận overview is split for progressive loading.

    Returns ``[{id, kind, periods: [index, …]}, …]`` in the order the client should ask for them:
    ``kind="periods"`` parts covering :data:`DAI_VAN_OVERVIEW_CHUNK` decades each, then the single
    ``kind="story"`` part. The client labels each part from the period list it already has, so the
    step titles it shows are the real contents of the calls being made.
    """
    periods = _eligible_dai_van(chart)
    if not periods:
        return []
    indexes = [int(p["index"]) for p in periods]
    parts: list[dict] = []
    for start in range(0, len(indexes), DAI_VAN_OVERVIEW_CHUNK):
        chunk = indexes[start : start + DAI_VAN_OVERVIEW_CHUNK]
        parts.append({
            "id": f"periods:{start // DAI_VAN_OVERVIEW_CHUNK}",
            "kind": "periods",
            "periods": chunk,
        })
    parts.append({"id": DAI_VAN_STORY_PART, "kind": "story", "periods": list(indexes)})
    return parts


def dai_van_overview_part(chart: dict, part_id: str) -> dict | None:
    """One entry of :func:`dai_van_overview_parts` by id, or ``None`` when there is no such part."""
    for part in dai_van_overview_parts(chart):
        if part["id"] == str(part_id):
            return part
    return None


def interpret_dai_van_part(
    chart: dict, part_id: str, lang: str = "vi", context: str = ""
) -> str:
    """One part of the đại vận overview — a couple of decades, or the closing picture.

    ``context`` is the technical prose already produced for the earlier parts. The picture layer is
    a *retelling* and may not introduce evidence of its own, so it is shown what it is retelling;
    when the earlier parts are not to hand it falls back to the chart brief alone, which is the same
    evidence in a less digested form.
    """
    lang = _norm_lang(lang)
    part = dai_van_overview_part(chart, part_id)
    if part is None:
        raise LLMError(
            "Không có phần luận giải này." if lang != "en" else "No such part of the reading."
        )
    brief = _brief_for(chart, lang, all_periods=True, lock_scope=("bazi",))
    if part["kind"] == "story":
        return _interpret_dai_van_story(chart, brief, context, lang)
    return _interpret_dai_van_periods(chart, brief, part, lang)


def _interpret_dai_van_periods(chart: dict, brief: str, part: dict, lang: str) -> str:
    """The technical paragraphs for the decades of one part — no picture block, no closing list."""
    periods_text, just_finished, running = _dai_van_period_lines(chart, part["periods"])
    if not periods_text:
        raise LLMError(
            "Không có đại vận nào để luận giải." if lang != "en" else "No major periods to interpret."
        )
    check_vi, check_en = _verifiable_period_note(chart, just_finished, running)
    first = part["id"].endswith(":0")
    names = ", ".join(str(i) for i in part["periods"])
    if lang == "en":
        opening = (
            "Open with ONE short paragraph — three or four sentences, no more — on the overall arc "
            "of the life across all the decades in the chart data: which stretches look strongest "
            "and which hardest, and why. Then move to the periods below. "
            if first
            else "Do not write a general opening and do not summarise the life as a whole — another "
            "part of this section already does that. Start straight at the first period below. "
        )
        instructions = (
            _BASE_PERSONA_EN
            + " You are writing PART of an overview of a life's major periods (đại vận). "
            + opening
            + f"WRITE ABOUT THESE MAJOR PERIODS ONLY: {names}. Not one word about any other period "
            + "— they are covered by the other parts and repeating them would duplicate the "
            + "section. "
            + "ONE PARAGRAPH PER MAJOR PERIOD, WITH A LINE BREAK BETWEEN THEM, each opening in "
            + "exactly the form 'Đại vận <number> · <first age>–<last age> tuổi (<first year>–<last "
            + "year>): ' before the content. Three to five sentences each. Never cover two periods "
            + "in one paragraph. "
            + "This section is about MOVEMENT and TIMING only: it must not restate the personality "
            + "or career sections, must not re-describe who this person is, and every claim must be "
            + "tied to a named period and the palace it rotates onto. Say where the turns are — "
            + "what the period hands on to the next, and what changes at the handover. "
            + _DAI_VAN_SCOPE_EN
            + check_en
            + "No JSON, no headings, no bullet list, no closing summary and no list of the periods. "
            + "Do NOT write the plain-image block here: it is a separate part, so never write the "
            + f"line '{DAI_VAN_STORY_LABEL_EN}:' and never retell any of this as a picture."
        )
    else:
        opening = (
            "Mở đầu bằng ĐÚNG MỘT đoạn ngắn — ba bốn câu, không hơn — về cung đường chung của cả "
            "cuộc đời qua các đại vận trong dữ liệu: chặng nào mạnh nhất, chặng nào khó nhất, vì "
            "sao. Rồi chuyển ngay sang các đại vận ở dưới. "
            if first
            else "Không viết đoạn mở đầu chung và không tóm tắt lại cả cuộc đời — phần khác của mục "
            "này đã làm việc đó. Vào thẳng đại vận đầu tiên ở dưới. "
        )
        instructions = (
            _BASE_PERSONA
            + " Bạn đang viết MỘT PHẦN của mục tổng quan chuỗi đại vận. "
            + opening
            + f"CHỈ VIẾT VỀ CÁC ĐẠI VẬN SAU: {names}. Không nói một chữ nào về đại vận khác — "
            + "những vận đó do các phần khác viết, nhắc lại ở đây là trùng lặp. "
            + "MỖI ĐẠI VẬN MỘT ĐOẠN RIÊNG, XUỐNG DÒNG GIỮA CÁC ĐOẠN, mỗi đoạn mở đầu bằng đúng dạng "
            + "'Đại vận <số> · <tuổi đầu>–<tuổi cuối> tuổi (<năm đầu>–<năm cuối>): ' rồi mới tới "
            + "nội dung. Mỗi đoạn ba đến năm câu. Không gộp hai đại vận vào cùng một đoạn. "
            + "Mục này CHỈ nói về SỰ CHUYỂN ĐỘNG và THỜI ĐIỂM: không kể lại mục tính cách hay mục "
            + "công việc, không mô tả lại con người này là ai, và mọi nhận định phải gắn với một đại "
            + "vận cụ thể cùng cung mà vận đó xoay tới. Hãy nói rõ mốc chuyển: vận này giao sang vận "
            + "sau ở chỗ nào, và cái gì đổi ở chỗ giao đó. "
            + _DAI_VAN_SCOPE_VI
            + check_vi
            + "Không dùng JSON, không thêm tiêu đề, không gạch đầu dòng, không viết đoạn kết chung "
            + "và không liệt kê lại các đại vận. "
            + "TUYỆT ĐỐI KHÔNG viết khối hình ảnh ở phần này: đó là một phần riêng, nên không được "
            + f"viết dòng '{DAI_VAN_STORY_LABEL_VI}:' và không được kể lại bằng hình ảnh."
        )
    return _respond_checked(
        instructions,
        brief + "\n\nCác đại vận cần luận lần này:\n" + periods_text,
        _MAX_DAI_VAN_PART_TOKENS,
        chart,
        timeout=_DAI_VAN_PART_TIMEOUT_SECONDS,
        lang=lang,
    )


def _interpret_dai_van_story(chart: dict, brief: str, context: str, lang: str) -> str:
    """The plain-image block alone — the same second layer the whole-section reading closes on."""
    periods_text, _, _ = _dai_van_period_lines(chart)
    if lang == "en":
        instructions = (
            _BASE_PERSONA_EN
            + " The technical reading of this life's major periods is already written and is quoted "
            + "below. Your whole job now is the plain retelling that closes the section: write "
            + "ONLY that block and nothing before it — no technical paragraphs, no recap, no "
            + "period-by-period argument."
            + _DAI_VAN_STORY_CORE_EN
            + _DAI_VAN_STORY_OVERVIEW_EN
        )
    else:
        instructions = (
            _BASE_PERSONA
            + " Phần luận kĩ thuật của chuỗi đại vận đã viết xong và được trích ở dưới. Việc của bạn "
            + "lúc này CHỈ là phần kể lại dễ hiểu để khép lại mục: chỉ viết khối đó, không viết gì "
            + "trước nó — không đoạn kĩ thuật, không tóm tắt lại, không luận từng vận nữa."
            + _DAI_VAN_STORY_CORE_VI
            + _DAI_VAN_STORY_OVERVIEW_VI
        )
    quoted = (context or "").strip()
    body = brief + "\n\nCác đại vận:\n" + periods_text
    if quoted:
        body += "\n\nPhần luận kĩ thuật đã viết (chỉ được kể lại những gì có ở đây):\n" + quoted
    return _respond_checked(
        instructions,
        body,
        _MAX_DAI_VAN_PART_TOKENS,
        chart,
        timeout=_DAI_VAN_TIMEOUT_SECONDS,
        lang=lang,
    )


def interpret_dai_van_detail(chart: dict, index: int, lang: str = "vi") -> str:
    """A detailed, year-by-year reading of one đại vận, chosen by its ``index``."""
    lang = _norm_lang(lang)
    by_index = {int(p["index"]): p for p in _eligible_dai_van(chart)}
    period = by_index.get(int(index))
    if period is None:
        raise LLMError(
            "Không tìm thấy đại vận này (hoặc đại vận bắt đầu sau 80 tuổi)."
            if lang != "en"
            else "That major period was not found (or it begins past age 80)."
        )
    # This section reports ONE đại vận, so the controller pins both the period and the layer: every
    # palace it names is a đại vận palace unless it explicitly wears the natal or lưu niên label.
    brief = _brief_for(
        chart, lang, period_index=int(period["index"]), focus_layer=synthesis.LAYER_DECADE,
        lock_scope=("bazi",),
    )
    years = _period_years(chart, period)
    end_age = int(period["endAge"])
    stars_text = ", ".join(period["stars"]) or (
        "vô chính diệu — mượn "
        + (", ".join(period.get("borrowedStars") or []) or "chính tinh đối cung")
        + f" từ cung {period.get('borrowedFrom', '')}"
    )
    van_hoa_text = "; ".join(
        f"{item.get('label', '')} {item.get('star', '')} ở cung theo vận "
        f"{item.get('palaceByVan', item.get('palace', ''))} (gốc {item.get('palace', '')})"
        for item in period.get("tuHoa") or []
    )
    header = (
        f"Đại vận {period['index']} (LỚP TỬ VI): {period['startAge']}-{end_age} tuổi, "
        f"cung {period['palace']} tại {period['branchName']}, can cung đại vận "
        f"{period.get('can', '?')} (Ngũ Hổ Độn — đây là CAN CUNG TỬ VI, chỉ dùng để lấy tứ hóa của "
        f"vận; KHÔNG phải trụ đại vận Bát Tự và KHÔNG được đem so với nhật chủ hay quy ra thập "
        f"thần), các sao: {stars_text}.\n"
        f"Trong mười năm này, chính cung đại vận là MỆNH VẬN — mười một cung còn lại được an lại từ "
        f"đó, nên mỗi hóa dưới đây ghi cả hai lớp: cung theo vận và cung nguyên cục.\n"
        f"Tứ hóa CỦA ĐẠI VẬN NÀY (bắt buộc dùng đúng bộ này và cung theo vận, không chỉ dùng tên "
        f"cung nguyên cục): {van_hoa_text}."
    )
    # The Bát Tự pillars living under this same stretch of life, with their own ages. A Tử Vi decade
    # almost always straddles two of them, and that mismatch is the point: it is what makes borrowing
    # one system's age label for the other system's pillar impossible to do by accident.
    bazi_overlap = _bazi_overlap_text(chart, int(period["startAge"]), end_age)
    if bazi_overlap:
        header += "\n" + bazi_overlap.lstrip(" |").strip()
    # The finished cung hạn of this decade. Both the heading above and the year lines below read it,
    # which is precisely the bug being fixed: the two used to be produced independently and came out
    # in opposite directions inside one section.
    han_rows = period.get("hanPalaces") or []
    if han_rows:
        header += (
            "\nMƯỜI HAI CUNG HẠN CỦA ĐẠI VẬN NÀY (bảng đã an sẵn, chiều nghịch từ Mệnh vận — "
            "Huynh Đệ hạn là chi Mệnh vận trừ 1; BẮT BUỘC tra bảng này cho mọi tên cung theo vận, "
            "ở cả phần mở đầu lẫn từng dòng năm, TUYỆT ĐỐI không tự an lại và không được an theo "
            "chiều thuận): "
            + "; ".join(
                f"{r.get('branchName', '')} = {r.get('hanPalace', '')} hạn (cung gốc "
                f"{r.get('natalPalace', '')})"
                for r in han_rows
            )
            + "."
        )
    header += "\n  " + _twin_note(period, _eligible_dai_van(chart))
    for note in period.get("tuHoaNotes") or []:
        header += f"\n  • {note}"
    for line in _variance_lines(period.get("tuHoaVariance"), f"đại vận {period.get('index', '')}"):
        header += "\n" + line.strip()
    years_text = "\n".join(
        f"- {y['year']} ({y['name']}), {y['age']} tuổi — chi năm {tuvi_chi_name(y['branch'])}, "
        f"cung theo vận: {y['hanPalace']} hạn (cung gốc {y['natalPalace']})"
        f" [{provenance.annual_claim(chart, int(y['year']))['provenanceType']}]"
        for y in years
    )
    # Every one of these lines is written in the same voice, and until this block existed nothing on
    # the page said that exactly one of them — the viewing year — has a lưu niên behind it. The rest
    # are the year pillar plus this decade's board, which is real evidence and is not an annual
    # chart. The tag on each line is the engine's answer; the rule below is what may be done with it.
    years_text += "\n" + _provenance_rule_vi(chart)
    if lang == "en":
        instructions = (
            _BASE_PERSONA_EN
            + " Interpret in DETAIL the single major period (đại vận) described below. Structure the "
            + "answer in four parts, plain text only: (1) an opening paragraph naming the main theme "
            + "of this period — how the rotated period palace, major stars, tứ hóa and the five elements interact; "
            + "keep it short, it is evidence, not an essay. That same paragraph must contain one "
            + "sentence reading the BÁT TỰ LUCK PILLAR covering this stretch (given at the top of the "
            + "data): name the full pillar, translate it into ten gods against the day master, and "
            + "state any clash or combination between its branch and the four pillars' branches — "
            + "quoting the Bát Tự system's OWN ages, never the Tử Vi ones, and saying plainly that "
            + "the two systems' decade boundaries do not coincide; "
            + "(2) a year-by-year reading, one line per year, each line beginning with the civil year "
            + "and its can-chi, e.g. '2026 Bính Ngọ:', followed by 2-3 sentences on that year's trend "
            + "from how the year's can-chi meets the chart — each year line MUST use the rotated "
            + "period palace already given on that line (and in the twelve cung hạn table above), "
            + "never a palace you worked out yourself and never the opposite direction; (3) a part beginning 'Notes:' with "
            + "2-3 things to keep across the whole period (health, key relationships, how to relieve "
            + "the pressure); (4) "
            + _DAI_VAN_STORY_DETAIL_EN
            + "Interpret only the years listed. Write in English, no "
            + "JSON, no Markdown headings."
            + _DAI_VAN_STORY_CORE_EN
        )
    else:
        instructions = (
            _BASE_PERSONA
            + " Hãy luận giải CHI TIẾT đúng một đại vận được mô tả dưới đây. Trình bày bốn phần, chỉ "
            + "dùng văn bản thuần: (1) một đoạn mở đầu nêu chủ đề chính của đại vận — cung theo vận, chính tinh, "
            + "tứ hóa và ngũ hành tương tác ra sao; giữ đoạn này ngắn, đây là chứng cứ chứ không phải "
            + "bài văn. Ngay trong đoạn này phải có một câu đọc TRỤ ĐẠI VẬN BÁT TỰ phủ lên quãng tuổi "
            + "này (đã ghi ở đầu dữ liệu): gọi đủ can chi, quy ra thập thần so với nhật chủ, và nêu "
            + "xung/hợp giữa chi của trụ với các chi trong tứ trụ — kèm mốc tuổi RIÊNG của hệ Bát Tự, "
            + "không mượn mốc tuổi Tử Vi, và nói rõ hai hệ không trùng mốc; "
            + "(2) luận giải TỪNG NĂM, mỗi năm một dòng, bắt đầu "
            + "bằng năm dương lịch và can chi, ví dụ '2026 Bính Ngọ:', rồi 2-3 câu về xu hướng năm đó "
            + "từ cách can chi của năm gặp lá số — mỗi dòng năm PHẢI dùng đúng tên 'cung theo vận' đã "
            + "ghi sẵn trên chính dòng đó (và trong bảng mười hai cung hạn ở trên), tuyệt đối không "
            + "tự an lại cung và không đổi chiều an; (3) phần bắt đầu bằng 'Lưu ý:' gồm 2-3 điều cần "
            + "giữ suốt đại vận (sức khỏe, quan hệ thân cận, cách hóa giải áp lực); (4) "
            + _DAI_VAN_STORY_DETAIL_VI
            + "Chỉ luận các năm "
            + "được liệt kê. Viết bằng tiếng Việt, không dùng JSON, không thêm tiêu đề "
            + "Markdown."
            + _DAI_VAN_STORY_CORE_VI
        )
    body = brief + "\n\n" + header + "\n\nCác năm trong đại vận này:\n" + years_text
    return _respond_checked(
        instructions,
        body,
        _MAX_DAI_VAN_DETAIL_TOKENS,
        chart,
        timeout=_DETAIL_TIMEOUT_SECONDS,
        period_index=int(period["index"]),
        focus_layer=synthesis.LAYER_DECADE,
        lang=lang,
    )


def answer_question(chart: dict, question: str, history: list[dict], lang: str = "vi") -> str:
    """Answer a free-form question about the chart, grounded in its data."""
    lang = _norm_lang(lang)
    question = (question or "").strip()
    if not question:
        raise LLMError("Chưa có câu hỏi nào." if lang != "en" else "No question was asked.")
    brief = _brief_for(chart, lang)
    convo = ""
    for turn in (history or [])[-8:]:
        if lang == "en":
            role = "Reader" if turn.get("role") == "user" else "You"
        else:
            role = "Người xem" if turn.get("role") == "user" else "Bạn"
        text = (turn.get("content") or "").strip()
        if text:
            convo += f"{role}: {text}\n"
    if lang == "en":
        instructions = (
            _BASE_PERSONA_EN
            + " The reader is chatting with you about their chart. Answer directly and clearly; if "
            + "they ask about a term or a star name, explain it plainly and relate it to their "
            + "chart. When the question checks or disputes a placement, a brightness grade or an "
            + "age span, LOOK IT UP in the chart data first and quote the line you found (star = "
            + "palace + branch) before drawing any conclusion — never answer such a question by "
            + "recomputing the placement, and if the data shows the reader is right, say so plainly "
            + "in the first sentence. Answer in English, 2-6 sentences, no JSON."
        )
        user = f"CHART:\n{brief}\n\n"
        if convo:
            user += f"EARLIER CONVERSATION:\n{convo}\n"
        user += f"QUESTION: {question}"
    else:
        instructions = (
            _BASE_PERSONA
            + " Người xem đang trò chuyện với bạn về lá số của họ. Trả lời trực tiếp, dễ hiểu; nếu họ "
            + "hỏi về một thuật ngữ hay tên sao, hãy giải thích rõ ràng và liên hệ với lá số của họ. "
            + "Khi câu hỏi kiểm tra hoặc phản biện một vị trí sao, một độ sáng hay một khoảng tuổi, "
            + "trước hết hãy TRA trong dữ liệu lá số và trích đúng dòng tìm được (sao = cung + chi) "
            + "rồi mới kết luận — tuyệt đối không trả lời loại câu hỏi này bằng cách an sao lại; nếu "
            + "dữ liệu cho thấy người xem đúng thì phải thừa nhận ngay ở câu đầu tiên. "
            + "Trả lời bằng tiếng Việt, 2-6 câu, không dùng JSON."
        )
        user = f"LÁ SỐ:\n{brief}\n\n"
        if convo:
            user += f"HỘI THOẠI TRƯỚC ĐÓ:\n{convo}\n"
        user += f"CÂU HỎI: {question}"
    return _respond_checked(instructions, user, 1500, chart, lang=lang)


# The voice dictation cleaner needs very little room — it returns one tidy question, not a reading.
_DICTATION_MAX_OUTPUT_TOKENS = 600

_DICTATION_SYSTEM_VI = (
    "Bạn giúp biến lời nói đọc chính tả (có thể rời rạc, lặp từ, thiếu dấu câu) của người dùng "
    "thành MỘT câu hỏi hoặc câu nói rõ ràng, ngắn gọn, đúng ngữ pháp tiếng Việt để gửi cho trợ lý "
    "AI về lá số tử vi. Giữ nguyên toàn bộ ý và chi tiết cụ thể người nói đưa ra (tên sao, cung, "
    "con số); không thêm thông tin không được nói tới; không trả lời câu hỏi. "
    "Chỉ trả về đúng nội dung câu hỏi đã được làm gọn — không thêm lời dẫn, dấu ngoặc kép hay chú thích."
)

_DICTATION_SYSTEM_EN = (
    "You turn a user's dictated speech (which may be rambling, repetitive or unpunctuated) into a "
    "SINGLE clear, concise, grammatical question or message to send to an AI assistant about a "
    "Vietnamese astrology (tử vi) chart. Preserve every concrete detail the speaker gave (star "
    "names, palaces, numbers); do not add anything that was not spoken; do not answer the question. "
    "Return ONLY the cleaned-up question text — no preamble, no quotes, no commentary."
)


def format_dictation(transcript: str, lang: str = "vi") -> str:
    """Shape a raw voice transcript into one clear chat question, in the reader's language.

    This is the LM half of the chat's voice input: the browser recognises continuous speech with a
    short-lived Azure Speech token, then posts the raw transcript here for luna to tidy into a
    well-formed question, which the page drops into the chat box. Raises :class:`LLMError` on any
    failure so the route can return a clean 502/503.
    """
    lang = _norm_lang(lang)
    transcript = (transcript or "").strip()
    if not transcript:
        raise LLMError("Chưa nghe thấy nội dung nào." if lang != "en" else "Nothing was dictated.")
    instructions = _DICTATION_SYSTEM_EN if lang == "en" else _DICTATION_SYSTEM_VI
    user = (
        f"DICTATED SPEECH:\n{transcript}"
        if lang == "en"
        else f"LỜI NÓI ĐỌC CHÍNH TẢ:\n{transcript}"
    )
    return _respond(instructions, user, _DICTATION_MAX_OUTPUT_TOKENS)


_BIRTH_SPEECH_MAX_OUTPUT_TOKENS = 400

_BIRTH_SPEECH_SYSTEM = (
    "You extract birth data from a short dictated sentence and return ONLY a minified JSON object. "
    "Keys: day (1-31), month (1-12), year (1900-2100), hour (0-23), minute (0-59), "
    'gender ("nam" for male, "nữ" for female). '
    "Use null for anything the speaker did not state — never guess, never fill a field from "
    "today's date, and never invent a year. "
    "The speech is usually Vietnamese: 'ngày' = day, 'tháng' = month, 'năm' = year, 'giờ' = hour, "
    "'phút' = minute, 'mùng'/'mồng' introduces a day. Dates are day-first. "
    "A year may be spoken digit by digit ('một chín tám bảy' = 1987) or as a whole number "
    "('một nghìn chín trăm tám mươi bảy' = 1987). "
    "In '10 giờ 30' the hour is 10 and the minute is 30 — the number BEFORE 'giờ' is the hour. "
    "Apply 'chiều'/'tối' (afternoon/evening, pm) and 'sáng' (morning, am) to a 12-hour reading. "
    "The date is the solar (dương lịch) calendar; do not convert anything. "
    'Example: "mùng 6 tháng 5 năm 1987, 10 giờ 30 sáng, nữ" -> '
    '{"day":6,"month":5,"year":1987,"hour":10,"minute":30,"gender":"nữ"}. '
    "Return the JSON object and nothing else — no prose, no code fence."
)


def parse_birth_speech(transcript: str, lang: str = "vi") -> dict:
    """Extract birth fields from a dictated sentence, as a plain dict of ints and a gender string.

    This is the **gap-filler** behind ``birth_speech.parse``: the deterministic reader runs first
    and this is only asked for the fields it could not see, so a deployment with no model still
    fills the form by voice. Values it cannot find come back absent rather than as a guess, which
    is why the prompt is emphatic about ``null`` — a hallucinated year is worse than an empty box,
    because the reader has no way to know it was invented.

    Raises :class:`LLMError` on any failure so the caller can fall back to the rule result.
    """
    lang = _norm_lang(lang)
    transcript = (transcript or "").strip()
    if not transcript:
        raise LLMError("Chưa nghe thấy nội dung nào." if lang != "en" else "Nothing was dictated.")
    raw = _respond(
        _BIRTH_SPEECH_SYSTEM,
        f"SPOKEN SENTENCE ({'Vietnamese' if lang != 'en' else 'English'}):\n{transcript}",
        _BIRTH_SPEECH_MAX_OUTPUT_TOKENS,
    )
    parsed = _parse_json_object(raw)
    if not parsed:
        raise LLMError("Model returned no JSON object for the dictated birth data.")
    out: dict = {}
    for key in ("day", "month", "year", "hour", "minute"):
        value = parsed.get(key)
        if isinstance(value, bool) or value is None:
            continue
        try:
            out[key] = int(value)
        except (TypeError, ValueError):
            continue
    gender = parsed.get("gender")
    if isinstance(gender, str):
        gender = gender.strip().lower()
        if gender in ("nam", "male", "m"):
            out["gender"] = "nam"
        elif gender in ("nữ", "nu", "female", "f"):
            out["gender"] = "nữ"
    return out


def _current_dai_van(chart: dict) -> dict | None:
    """The major period (đại vận) covering the person's current âm-age, or ``None``.

    Grounds a comparison in *when* the two people meet: the owner asked to use "the most recent đại
    vận currently under way" to read the pair, so we find the period whose age span contains today's
    âm-age (civil year − birth year + 1).
    """
    periods = chart.get("daiVan") or []
    if not periods:
        return None
    birth_year = _birth_year(chart)
    age_now = datetime.date.today().year - birth_year + 1
    for p in periods:
        try:
            start, end = int(p.get("startAge")), int(p.get("endAge"))
        except (TypeError, ValueError):
            continue
        if start <= age_now <= end:
            return p
    # Before the first period begins, fall back to the earliest one so a young chart still anchors.
    return min(periods, key=lambda q: int(q.get("startAge", 999)), default=None)


def _dai_van_brief(chart: dict, lang: str) -> str:
    """One line describing the current đại vận of ``chart`` — palace, branch, its stars and years."""
    p = _current_dai_van(chart)
    if not p:
        return "—"
    birth_year = _birth_year(chart)
    try:
        start, end = int(p.get("startAge")), int(p.get("endAge"))
    except (TypeError, ValueError):
        return "—"
    y0, y1 = birth_year + start - 1, birth_year + end - 1
    stars = ", ".join(p.get("stars") or []) or ("vô chính diệu" if lang != "en" else "no major star")
    palace = p.get("palace", "")
    branch = p.get("branchName", "")
    if lang == "en":
        return (f"major period {p.get('index', '?')}, ages {start}-{end} (~{y0}-{y1}), "
                f"palace {palace} ({branch}), Tử Vi palace stem {p.get('can', '?')} (Ngũ Hổ Độn — "
                f"for this period's transformations only, NOT a Bát Tự luck pillar), stars: {stars}"
                f"; period transformations: {_hoa_text(p.get('tuHoa'), period_branch_known=True)}"
                f"{_bazi_overlap_text(chart, start, end, lang)}")
    return (f"đại vận {p.get('index', '?')}, {start}-{end} tuổi (~{y0}-{y1}), "
            f"cung {palace} ({branch}), can cung Tử Vi {p.get('can', '?')} (Ngũ Hổ Độn — chỉ để lấy "
            f"tứ hóa vận, KHÔNG phải trụ vận Bát Tự), sao: {stars}"
            f"; tứ hóa vận: {_hoa_text(p.get('tuHoa'), period_branch_known=True)}"
            f"{_bazi_overlap_text(chart, start, end, lang)}")


def _bazi_overlap_text(chart: dict, start_age: float, end_age: float, lang: str = "vi") -> str:
    """The Bát Tự luck pillars covering a Tử Vi age band, with **their own** ages.

    Attached wherever a Tử Vi period is described, because the two grids do not line up: a Tử Vi
    decade normally straddles two Bát Tự pillars, and saying which — with the Bát Tự ages, never the
    Tử Vi ones — is what keeps a reading from captioning a pillar with the wrong decade.
    """
    pillars = bazi.pillars_overlapping(chart.get("baziLuck"), float(start_age), float(end_age))
    if not pillars:
        return ""
    listed = ", ".join(
        f"{p['name']} ({bazi.format_age(p['startAge'])}-{bazi.format_age(p['endAge'])}"
        + (" tuổi)" if lang != "en" else ")")
        for p in pillars
    )
    if lang == "en":
        return (
            f" | Bát Tự luck pillars overlapping this stretch (SEPARATE SYSTEM, its own ages): "
            f"{listed} — read the ten gods from these pillars, never from the palace stem"
        )
    return (
        f" | Trụ đại vận BÁT TỰ phủ lên quãng này (HỆ RIÊNG, mốc tuổi riêng): {listed} — mọi câu "
        "thập thần/nhật chủ phải đọc từ các trụ này, không đọc can cung Tử Vi"
    )


def compare_charts(chart_a: dict, chart_b: dict, deterministic: dict, lang: str = "vi") -> str:
    """A narrative reading of how two charts get along, grounded in both charts' data.

    ``deterministic`` is the structured result from :mod:`compare` (verdict, harmonies, conflicts) —
    handed to the model so its prose agrees with the computed tương hợp / xung khắc rather than
    inventing its own. There is **no compatibility percentage**: the reasons carry the judgement, so
    the model is told to talk about concrete harmonies and clashes, not a number. Each person's
    *current* đại vận is included so the reading is anchored in the period they are living now.
    Returns free text in the reader's language.
    """
    lang = _norm_lang(lang)
    brief_a = _chart_brief(chart_a)
    brief_b = _chart_brief(chart_b)
    dv_a = _dai_van_brief(chart_a, lang)
    dv_b = _dai_van_brief(chart_b, lang)
    harmonies = "; ".join(deterministic.get("harmonies") or []) or "—"
    conflicts = "; ".join(deterministic.get("conflicts") or []) or "—"
    verdict = deterministic.get("verdict") or ""
    if lang == "en":
        instructions = (
            _BASE_PERSONA_EN
            + " You are comparing TWO people's charts for compatibility (tương hợp) and conflict "
            + "(xung khắc). A rule engine has already computed the objective relationships; interpret "
            + "them warmly and concretely. Write 4-7 sentences in English: open with the overall fit, "
            + "then where the two genuinely complement each other, then where they are likely to "
            + "clash, and one practical suggestion. Where it helps, note how the đại vận each person "
            + "is in now shapes the fit right now. NEVER state a compatibility percentage or score — "
            + "talk about the concrete reasons instead. Do not contradict the computed points, do not "
            + "use JSON, and do not invent stars."
        )
        user = (
            f"CHART A (the viewer):\n{brief_a}\nCurrent đại vận of A: {dv_a}\n\n"
            f"CHART B (the other person):\n{brief_b}\nCurrent đại vận of B: {dv_b}\n\n"
            f"OVERALL VERDICT: {verdict}.\nHARMONIES: {harmonies}\nCONFLICTS: {conflicts}"
        )
    else:
        instructions = (
            _BASE_PERSONA
            + " Bạn đang so sánh HAI lá số để xét mức độ tương hợp và xung khắc giữa hai người. "
            + "Một bộ quy tắc đã tính sẵn các mối quan hệ khách quan; hãy luận giải ấm áp và cụ thể. "
            + "Viết 4-7 câu tiếng Việt: mở đầu bằng mức độ hợp tổng quan, rồi phần hai người thực sự "
            + "bổ khuyết cho nhau, rồi phần dễ xung khắc, và một lời khuyên thiết thực. Khi phù hợp, "
            + "hãy nói đại vận mỗi người đang đi hiện tại ảnh hưởng thế nào tới sự hợp/khắc lúc này. "
            + "TUYỆT ĐỐI không nêu phần trăm hay điểm số mức độ hợp — chỉ nói bằng các lý do cụ thể. "
            + "Không mâu thuẫn với các điểm đã tính, không dùng JSON, không bịa thêm sao."
        )
        user = (
            f"LÁ SỐ A (người xem):\n{brief_a}\nĐại vận hiện tại của A: {dv_a}\n\n"
            f"LÁ SỐ B (người kia):\n{brief_b}\nĐại vận hiện tại của B: {dv_b}\n\n"
            f"NHẬN ĐỊNH TỔNG QUAN: {verdict}.\nĐIỂM TƯƠNG HỢP: {harmonies}\nĐIỂM XUNG KHẮC: {conflicts}"
        )
    return _clean_output(
        _respond(instructions, user, _MAX_OUTPUT_TOKENS), lang, address=False
    )


def compare_charts_detail(chart_a: dict, chart_b: dict, deterministic: dict, lang: str = "vi") -> str:
    """A long, structured deep-dive into the two charts' compatibility, fetched on demand when the
    reader expands "detailed interpretation".

    Where :func:`compare_charts` is the 4-7 sentence overview, this is the full reading the owner
    asked for: it works through the pairing over the đại vận each person is in now (and the next
    one), separates clearly what is compatible from what is not, and closes with a "Tóm lại"/"In
    short" summary — no percentage anywhere, only reasoned classical analysis. Returns multi-paragraph
    free text with light section markers the client renders as headings.
    """
    lang = _norm_lang(lang)
    brief_a = _chart_brief(chart_a)
    brief_b = _chart_brief(chart_b)
    dv_a = _dai_van_brief(chart_a, lang)
    dv_b = _dai_van_brief(chart_b, lang)
    harmonies = "; ".join(deterministic.get("harmonies") or []) or "—"
    conflicts = "; ".join(deterministic.get("conflicts") or []) or "—"
    verdict = deterministic.get("verdict") or ""
    if lang == "en":
        instructions = (
            _BASE_PERSONA_EN
            + " You are writing a DETAILED compatibility reading of two people's charts. A rule "
            + "engine has computed the objective relationships; expand them into a grounded, concrete "
            + "reading. Structure it as plain text with these sections, each on its own line as a "
            + "short heading followed by its paragraphs: 'Compatible aspects:', 'Points of friction:', "
            + "'Reading through the current đại vận:' (use the đại vận each person is in now, and the "
            + "one just ahead, to show how the fit plays out over the coming years — name calendar "
            + "years and can-chi where the charts support it), and 'In short:' (a frank 2-4 sentence "
            + "summary of where the real risk and the real strength lie). Ground every claim in the "
            + "elements, branches, palaces and stars given. NEVER state a compatibility percentage or "
            + "score. Do not use JSON and do not invent stars."
        )
        user = (
            f"CHART A (the viewer):\n{brief_a}\nCurrent đại vận of A: {dv_a}\n\n"
            f"CHART B (the other person):\n{brief_b}\nCurrent đại vận of B: {dv_b}\n\n"
            f"OVERALL VERDICT: {verdict}.\nHARMONIES: {harmonies}\nCONFLICTS: {conflicts}"
        )
    else:
        instructions = (
            _BASE_PERSONA
            + " Bạn đang viết phần LUẬN GIẢI CHI TIẾT về mức độ hợp của hai lá số. Một bộ quy tắc đã "
            + "tính sẵn các quan hệ khách quan; hãy khai triển thành bài luận cụ thể, có căn cứ. Trình "
            + "bày bằng văn bản thuần, gồm các mục sau, mỗi tiêu đề ngắn nằm trên một dòng riêng rồi "
            + "tới các đoạn của nó: 'Phần hợp:', 'Phần không hợp:', 'Luận theo đại vận đang diễn ra:' "
            + "(dùng đại vận mỗi người đang đi hiện tại và đại vận kế tiếp để cho thấy sự hợp/khắc diễn "
            + "ra thế nào trong những năm tới — nêu năm dương lịch và can chi khi lá số cho phép), và "
            + "'Tóm lại:' (2-4 câu thẳng thắn nêu rủi ro thật và điểm mạnh thật nằm ở đâu). Mọi nhận "
            + "định phải bám vào ngũ hành, địa chi, cung và sao đã cho. TUYỆT ĐỐI không nêu phần trăm "
            + "hay điểm số. Không dùng JSON, không bịa thêm sao."
        )
        user = (
            f"LÁ SỐ A (người xem):\n{brief_a}\nĐại vận hiện tại của A: {dv_a}\n\n"
            f"LÁ SỐ B (người kia):\n{brief_b}\nĐại vận hiện tại của B: {dv_b}\n\n"
            f"NHẬN ĐỊNH TỔNG QUAN: {verdict}.\nĐIỂM TƯƠNG HỢP: {harmonies}\nĐIỂM XUNG KHẮC: {conflicts}"
        )
    return _clean_output(
        _respond(instructions, user, _MAX_DETAIL_TOKENS, timeout=_DETAIL_TIMEOUT_SECONDS),
        lang,
        address=False,
    )


def _respond_checked(
    instructions: str,
    input_text: str,
    max_output_tokens: int,
    chart: dict,
    timeout: int = _TIMEOUT_SECONDS,
    period_index: int | None = None,
    focus_layer: str | None = None,
    lang: str = "vi",
) -> str:
    """``_respond`` plus the synthesis validator — the gate every prose reading now goes through.

    The validator (:func:`synthesis.validate_narrative`) rejects the failures this ruleset refactor
    exists to stop: a hóa attributed to the wrong palace of the wrong layer, an invented cát–hung
    scalar, an automatic "Khoa giải Kỵ", an automatic career conclusion from Cự Môn Hóa Kỵ, and
    absolute loss / no-loss claims. A rejected reading is **regenerated once** with the exact
    violations quoted back; if it still violates, the offending sentences are dropped.

    Dropping a sentence is deliberately the last resort and deliberately not silent — it is logged —
    because a reading missing a sentence is recoverable, while a reading that names the wrong palace
    of the wrong layer is the specific defect that made this work necessary.

    Whatever survives that gate then goes through :func:`_clean_output`, which is the *presentation*
    gate: no internal id and no third-person pronoun reaches the reader, whichever branch above
    produced the text.

    Before any of that, :func:`synthesis.repair_facts` rewrites the fact tokens whose right answer
    the engine knows — a thập thần label that disagrees with the stem table, a palace role wearing
    another frame's suffix. Both are one-word defects inside otherwise sound sentences, so repairing
    beats both of the alternatives: a regeneration that costs a call and may reintroduce the error
    elsewhere, and a drop that costs the reader the whole observation.
    """
    text = _respond(instructions, input_text, max_output_tokens, timeout=timeout)
    text = _repair(text, chart, period_index)
    try:
        violations = synthesis.validate_narrative(text, chart, period_index, focus_layer)
    except Exception:  # pragma: no cover — never fail a reading because the validator did.
        _log.exception("fate_reader: synthesis validator failed")
        return _clean_output(text, lang)
    if not violations:
        return _clean_output(text, lang)
    _log.warning(
        "fate_reader: %d synthesis violation(s) %s — regenerating",
        len(violations),
        sorted({v.get("code", "") for v in violations}),
    )
    try:
        retry = _respond(
            instructions + synthesis.correction_prompt(violations),
            input_text,
            max_output_tokens,
            timeout=timeout,
        )
    except LLMError:
        return _clean_output(synthesis.strip_violations(text, violations), lang)
    retry = _repair(retry, chart, period_index)
    remaining = synthesis.validate_narrative(retry, chart, period_index, focus_layer)
    if not remaining:
        return _clean_output(retry, lang)
    _log.warning(
        "fate_reader: %d synthesis violation(s) survived the retry — dropping those sentences",
        len(remaining),
    )
    return _clean_output(synthesis.strip_violations(retry, remaining), lang)


def _repair(text: str, chart: dict, period_index: int | None = None) -> str:
    """``synthesis.repair_facts`` with the logging, and never fatal.

    The log line matters as much as the repair: a rising repair count is the only sign that the
    brief has stopped carrying a fact the model needs, and a silent fixer would hide exactly that.
    """
    try:
        fixed, repairs = synthesis.repair_facts(text, chart, period_index)
    except Exception:  # pragma: no cover — a reading must not fail because the repairer did.
        _log.exception("fate_reader: fact repair failed")
        return text
    if repairs:
        _log.warning(
            "fate_reader: repaired %d fact token(s) %s",
            len(repairs),
            [f"{r.get('kind')}: {r.get('from')} → {r.get('to')}" for r in repairs],
        )
    return fixed


# --- The reader's copy: one voice, and none of the engine's vocabulary ----------------------------
#
# The prompt asks for both of these, and the prompt is a request. This pass is the guarantee, and it
# is cheap: two regex families over the finished text, applied on every path that returns prose to a
# human. The synthesis records, the dependency report and ``/api/synthesis`` keep their ids — the
# scrub is on the reading, not on the data.

#: Third-person ways a reading referred to the reader. Each is unambiguous, so the swap is safe:
#: "người này thường…" and "bạn thường…" are the same sentence with the same grammar.
_ADDRESS_SWAPS_VI: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bđương\s+số\b", re.I), "bạn"),
    (re.compile(r"\bchủ\s+(?:của\s+)?lá\s+số(?:\s+này)?\b", re.I), "bạn"),
    (re.compile(r"\bngười\s+(?:có\s+)?lá\s+số\s+này\b", re.I), "bạn"),
    (re.compile(r"\bngười\s+này\b", re.I), "bạn"),
    (re.compile(r"\b(?:chị|cô|bà|anh|ông)\s+ấy\b", re.I), "bạn"),
)

#: An address term opening a sentence — "Chị nên…", "Bà đã…". Only the opening position is rewritten
#: and only when what follows is not a compound: "Chị gái", "Anh em", "Bà con" and "Ông bà" are
#: ordinary nouns of the reading (the Huynh Đệ and Phụ Mẫu sections are full of them), not the
#: reader. Mid-sentence occurrences are left alone rather than risked; the persona forbids them and
#: this pass exists to catch the ones that open a paragraph, which is where the drift was visible.
_ADDRESS_OPENER_VI = re.compile(
    r"(?:^|(?<=[.!?;:–—]\s)|(?<=\n))(?:Chị|Cô|Bà|Anh|Ông)\s+"
    r"(?!em\b|gái\b|trai\b|ruột\b|họ\b|rể\b|dâu\b|chồng\b|vợ\b|con\b|nội\b|ngoại\b|bà\b|ông\b"
    r"|ấy\b|cả\b|hai\b|ba\b|chú\b|dì\b|bác\b|xã\b)",
    re.M,
)


def _clean_output(text: str, lang: str = "vi", address: bool = True) -> str:
    """Strip the engine's identifiers, settle on one way of addressing the reader, and make sure no
    block reaches the page asserting something it never argued.

    ``address`` is off for the comparison readings: they are about two people, so "người này" is a
    genuine third person there and rewriting it to "bạn" would change who the sentence is about.

    **The render pass has to be last, and that is the point.** Three of the four broken blocks a
    reviewer found were not written broken — they were *made* broken by a later pass: a rejected
    sentence dropped out from under the "nhưng" that answered it, an internal-id scrub took the
    clause its aside lived in, a repair narrowed a line until only the no-rule disclaimer was left
    under its heading. A check that ran before those passes would have seen four sound paragraphs.
    So it runs here, after the last thing that edits prose, and it is deterministic: it deletes the
    unsupported claim or the connective with nothing to connect, and never writes a premise it does
    not have.
    """
    if not text:
        return text
    try:
        cleaned = synthesis.strip_internal_ids(text)
    except Exception:  # pragma: no cover — a reading must never fail because the scrubber did.
        _log.exception("fate_reader: internal-id scrub failed")
        cleaned = text
    if address and _norm_lang(lang) != "en":
        for pattern, word in _ADDRESS_SWAPS_VI:
            cleaned = pattern.sub(
                lambda m, w=word: (w[:1].upper() + w[1:]) if m.group(0)[:1].isupper() else w, cleaned
            )
        cleaned = _ADDRESS_OPENER_VI.sub("Bạn ", cleaned)
    return _render_repair(cleaned)


def _render_repair(text: str) -> str:
    """``render.repair`` with the logging, and never fatal.

    The log line is half the value. Every one of these is a *pipeline* fault rather than a model
    fault, so a rising count is the signal that some earlier pass has started eating premises — the
    thing that made this defect invisible for as long as it was.
    """
    try:
        fixed, repairs = render.repair(text)
    except Exception:  # pragma: no cover — a reading must not fail because the render gate did.
        _log.exception("fate_reader: render validation failed")
        return text
    if repairs:
        _log.warning(
            "fate_reader: %d render fault(s) repaired %s — a later pass is removing premises",
            len(repairs),
            [f"{r.get('code')}/{r.get('action')}: {str(r.get('sentence', ''))[:60]}" for r in repairs],
        )
    return fixed


def _respond(instructions: str, input_text: str, max_output_tokens: int, timeout: int = _TIMEOUT_SECONDS) -> str:
    """Ask luna, and fall over to the backup deployment when the main one cannot answer.

    Every call in this module goes through here, so the failover is the transport's property rather
    than something each of the twenty call sites has to remember. The two endpoints are byte
    compatible — same v1 Responses body, same deployment name — so a failover changes nothing about
    the request except which resource receives it.

    A failover is always **logged at warning level**. A backup that answers silently is worse than
    no backup at all: the reader sees a normal reading, and a main-resource outage that ought to be
    fixed within the hour becomes invisible for as long as the backup holds.
    """
    targets = _targets()
    if not targets:
        raise LLMError("Tính năng luận giải chưa được cấu hình trên máy chủ.")
    main_configured = bool(endpoint() and _key() and deployment())

    first_error: LLMError | None = None
    errors: dict[str, LLMError] = {}
    for index, (label, url, key, model) in enumerate(targets):
        payload = json.dumps(
            {
                "model": model,
                "instructions": instructions,
                "input": input_text,
                "max_output_tokens": max_output_tokens,
            }
        ).encode("utf-8")
        try:
            raw = _request(label, url, key, payload, timeout)
        except _Unusable as exc:
            errors[label] = exc.error
            if first_error is None:
                first_error = exc.error
            if label == "luna":
                _note_main_down()
            if index + 1 < len(targets):
                _log.warning(
                    "fate_reader: %s unusable (%s) — failing over to %s",
                    label, exc.summary, targets[index + 1][0],
                )
                continue
            # Nothing left to try. Report main's failure by preference: it describes the endpoint the
            # app is meant to be running on, and it is the one an operator has to act on.
            _log.error("fate_reader: every luna endpoint failed — last was %s (%s)", label, exc.summary)
            raise (errors.get("luna") or first_error or exc.error)

        if label == "luna":
            _note_main_up()
        elif main_configured:
            # The backup answered while a main is configured. Warn on *every* such call, not once:
            # a failover that stops being reported is a main-resource outage the app has learnt to
            # live with, and the point of the log is that somebody notices and fixes it.
            _log.warning("fate_reader: reading served by %s — main luna is not answering", label)
        text = _extract_text(raw)
        if not text:
            # An empty or truncated reply is a token-budget fault, not a broken resource: the backup
            # would spend the same ceiling on the same reasoning and come back just as empty.
            raise LLMError(_empty_reason(raw))
        return text

    raise (first_error or LLMError("Không kết nối được tới mô hình."))


class _Unusable(Exception):
    """One endpoint could not answer. Carries the error to report if there is nothing left to try."""

    def __init__(self, error: LLMError, summary: str) -> None:
        super().__init__(summary)
        self.error = error
        self.summary = summary


def _request(label: str, url: str, key: str, body: bytes, timeout: int) -> str:
    """One endpoint's raw reply, with the busy-model retries. Raises :class:`_Unusable` otherwise."""
    deadline = time.monotonic() + timeout + _RETRY_BUDGET_SECONDS
    attempt = 0
    while True:
        request = urllib.request.Request(
            url,
            data=body,
            method="POST",
            headers={"Content-Type": "application/json", "api-key": key},
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return response.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            detail = ""
            try:
                detail = exc.read().decode("utf-8")[:300]
            except Exception:  # noqa: BLE001 — best-effort diagnostics only.
                detail = ""
            # 429 and 5xx are the shape of "the resource is busy right now", not "your request is
            # wrong": luna shares one Azure key with realtime and FLUX, and a reader who opens
            # several sections at once can genuinely out-run its rate limit. Backing off briefly
            # turns what the reader saw as a connection error into a slightly slower answer. A 4xx
            # that is not 429 is our fault and is never retried.
            if not _retryable(exc.code) or attempt >= _MAX_RETRIES:
                error = LLMError(f"Mô hình trả về HTTP {exc.code}. {detail}".strip())
                if exc.code in _NO_FAILOVER_STATUSES:
                    # Our request is malformed. The backup rejects it identically, so trying it only
                    # doubles the wait and buries our own bug under a second failure.
                    raise error from exc
                raise _Unusable(error, f"HTTP {exc.code}") from exc
            delay = _retry_delay(attempt, exc.headers.get("Retry-After") if exc.headers else None)
            if time.monotonic() + delay >= deadline:
                error = LLMError(f"Mô hình trả về HTTP {exc.code}. {detail}".strip())
                raise _Unusable(error, f"HTTP {exc.code}, retries exhausted") from exc
            _log.info("fate_reader %s %s — retrying in %.1fs", label, exc.code, delay)
            time.sleep(delay)
            attempt += 1
        except (urllib.error.URLError, OSError, TimeoutError) as exc:
            raise _Unusable(
                LLMError(f"Không kết nối được tới mô hình: {exc}"), f"{type(exc).__name__}: {exc}"
            ) from exc


def _retryable(status: int) -> bool:
    """Whether an HTTP status from luna is worth trying again (busy, not wrong)."""
    return status == 429 or 500 <= status < 600


def _retry_delay(attempt: int, retry_after: str | None) -> float:
    """How long to wait before retry ``attempt``: the service's own advice, else a short backoff."""
    if retry_after:
        try:
            advised = float(retry_after)
        except (TypeError, ValueError):
            advised = 0.0
        if 0 < advised <= _MAX_RETRY_DELAY:
            return advised
    return min(_MAX_RETRY_DELAY, _BASE_RETRY_DELAY * (2 ** attempt))


def _empty_reason(raw: str) -> str:
    """Why a reply carried no text — so an exhausted token budget is not reported as a blank model.

    A reasoning model spends the same ceiling on thinking and on prose, so a budget that is too small
    comes back ``status: incomplete`` with the whole allowance burnt on reasoning. That is a
    configuration fault with an obvious fix, and it used to reach the log as "the model returned
    nothing", which points at the wrong thing entirely.
    """
    try:
        data = json.loads(raw)
    except ValueError:
        return "Mô hình không trả về nội dung nào."
    if isinstance(data, dict) and data.get("status") == "incomplete":
        reason = (data.get("incomplete_details") or {}).get("reason") or "incomplete"
        return f"Mô hình dừng giữa chừng ({reason}) nên không có nội dung để hiển thị."
    return "Mô hình không trả về nội dung nào."


def _extract_text(raw: str) -> str:
    try:
        data = json.loads(raw)
    except ValueError:
        return ""
    if isinstance(data, dict):
        direct = data.get("output_text")
        if isinstance(direct, str) and direct.strip():
            return direct.strip()
        chunks = []
        for item in data.get("output", []) or []:
            if not isinstance(item, dict):
                continue
            for piece in item.get("content", []) or []:
                if isinstance(piece, dict):
                    value = piece.get("text")
                    if isinstance(value, str) and value.strip():
                        chunks.append(value)
        if chunks:
            return "\n".join(chunks).strip()
    return ""


def _parse_json_object(text: str) -> dict:
    """Pull the first JSON object out of the model's reply, tolerant of stray wrapping."""
    text = (text or "").strip()
    if not text:
        return {}
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return parsed
    except ValueError:
        pass
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        try:
            parsed = json.loads(text[start : end + 1])
            if isinstance(parsed, dict):
                return parsed
        except ValueError:
            return {}
    return {}
