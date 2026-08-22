"""Semantic-fidelity and provenance audit of the 69 auxiliary-star meanings.

Why this file exists
====================

:mod:`fate_reader.aux_stars` shipped 90 auxiliary stars carrying exactly one coverage status each,
and 69 of them carry a *meaning this registry wrote* (81 ``INTERPRETABLE`` minus the twelve vòng
Tràng Sinh, whose meaning ``product_interpretation`` owns). Coverage was proved. **Fidelity was
not**: nothing anywhere asked whether the sentence the product publishes for a star is the thing the
doctrine actually says, or how far the twelve-palace projection carries it away from that.

That question cannot be answered by a program, so this file is deliberately two things at once:

* a **hand-made judgement** — one provenance label and one doctrinal proposition per star, written by
  a reviewer, because "what does the source actually claim" is not derivable from the code;
* a **machine-checked binding of that judgement to the code it judges** — the labels are keyed to
  the registry's own speaking set, and every judged sentence is fingerprinted, so an edit to a
  meaning **invalidates the audit loudly** instead of leaving a stale verdict attached to changed
  text.

The second half is the whole point. An audit written into a markdown file and never re-checked is
indistinguishable from an audit that was right once and is wrong now, and that is precisely the
failure mode the registry's own coverage audit was built to avoid (it counts against
``tuvi.star_inventory``, never against its own keys). The same discipline is applied here one level
up: this tool never asks the audit what the audit covers.

The four provenance labels
==========================

They answer *how far the published sentence is from the source*, and they are ordered by distance.
They are **not** a quality ranking: a good ``PRODUCT_ABSTRACTION_FROM_SOURCE`` is worth more to a
reader than a timid ``SOURCE_SUPPORTED_SEMANTIC``. They say what may be defended by pointing at a
book, and what may not.

``SOURCE_SUPPORTED_SEMANTIC``
    The product's core proposition restates a semantic field the classical Vietnamese material
    states in substantially the same terms. The rewrite changed the voice, not the claim.

``PRODUCT_ABSTRACTION_FROM_SOURCE``
    Doctrine states an **event- or outcome-level** claim; the product has lifted it to a mechanism
    or a dimension. Traceable to the source, but the lifting step belongs to the product — and it is
    the step where meaning silently widens.

``PRODUCT_INTERPRETATION_ONLY``
    A reasonable sentence the product invented. Doctrine is either silent on the field being
    asserted, says something materially narrower, or (twice here) was *deliberately* declined by an
    earlier phase of this same product.

``SOURCE_PENDING``
    The sources this ruleset names do not settle the semantic content, so the published meaning
    rests on a choice nobody has recorded. Distinct from the registry's own ``SOURCE_PENDING``
    *status*, which withholds the meaning entirely; here a meaning **is** being published on an
    unsettled basis.

What this tool does not do
==========================

It changes nothing. It adds no star, no meaning, no source record and no code path — the task it
was written for said, in terms, to leave the shipped registry alone. It reads, judges, and fails
when the thing it judged has moved.

The v1.1 pass, and why this file is now also a regression test
==============================================================

``FR_AUX_STAR_REGISTRY_v1.1`` acted on this audit: the eleven ungrounded clauses of §8.2 were
retired or rewritten, ``favourable``/``difficult`` became projectable, noun substitution stopped
being a licence, the gender condition on Cô Thần / Quả Tú was applied, and ``doctrine`` stopped
being a constant. Two consequences for this file, and both were choices:

* **Every fingerprint moved, and the verdicts were re-read, not re-pasted.** That is the process the
  digest guard exists to force, and this is the first time it was exercised for real. The labels
  that changed are marked where they changed.
* **The mechanical findings now measure the fix.** P1/P2/P5/P6 were written to expose a defect and
  they still compute the same numbers from the same live registry — so they are now the proof the
  defect is gone, and :func:`check_v11_remedies` asserts each one rather than merely printing it.
  A finding that only ever printed would let the defect return in silence, which is the failure this
  whole file is about.

The clause findings of §8.2 are kept in :data:`RESOLVED_CLAUSE_FINDINGS` with what was done to each,
and the registry carries the same eleven fragments in ``aux_stars.RETIRED_CLAUSES`` as a live guard.
Two records of the same decision is deliberate: one says what was found, the other refuses to let it
come back.

Run it from ``webapp``::

    python tools\\fate_reader_aux_star_provenance_audit.py
    python tools\\fate_reader_aux_star_provenance_audit.py --digests   # print current fingerprints
"""

from __future__ import annotations

import hashlib
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fate_reader import aux_stars as ax  # noqa: E402
from fate_reader import domain_projection as dp  # noqa: E402
from fate_reader import product_interpretation as pi  # noqa: E402
from fate_reader import tuvi  # noqa: E402

AUDIT_ID = "FR_AUX_STAR_PROVENANCE_AUDIT_v1"
#: The registry content this audit was written against. Bump only with a re-read of the changed star.
AUDITED_REGISTRY_VERSION = "FR_AUX_STAR_REGISTRY_v1.1"

SOURCE_SUPPORTED = "SOURCE_SUPPORTED_SEMANTIC"
PRODUCT_ABSTRACTION = "PRODUCT_ABSTRACTION_FROM_SOURCE"
PRODUCT_ONLY = "PRODUCT_INTERPRETATION_ONLY"
SOURCE_PENDING = "SOURCE_PENDING"

LABELS: tuple[str, ...] = (SOURCE_SUPPORTED, PRODUCT_ABSTRACTION, PRODUCT_ONLY, SOURCE_PENDING)

#: One palace per axis, so a projection can be read without choosing twelve times.
PALACE_FOR_AXIS: dict[str, str] = {
    dp.AXIS_SELF: "Mệnh",
    dp.AXIS_CAREER: "Quan Lộc",
    dp.AXIS_WEALTH: "Tài Bạch",
    dp.AXIS_FAMILY: "Phu Thê",
    dp.AXIS_HEALTH: "Tật Ách",
}


class AuditError(AssertionError):
    """The audit and the registry disagree about what exists or about what it says."""


def _digest(*parts: str) -> str:
    return hashlib.sha256("\u241f".join(parts).encode("utf-8")).hexdigest()[:12]


def star_digest(star: ax.AuxStar) -> str:
    """A fingerprint of everything this audit formed a judgement about."""
    return _digest(star.core, star.favourable, star.difficult, star.role,
                   "|".join(star.dimensions), "|".join(star.boundaries),
                   "|".join(f"{k}={v}" for k, v in sorted(star.by_axis.items())))


# --- The judgement ------------------------------------------------------------------------------
#
# star -> (label, doctrinal proposition the meaning is answerable to, reviewer note).
# ``proposition`` is the source-side sentence, written as doctrine states it — an event or a field,
# not the product's abstraction of it. Where the two are the same sentence, that *is* the finding.

JUDGEMENT: dict[str, tuple[str, str, str]] = {
    # --- A. Trợ tinh và sát tinh ------------------------------------------------------------------
    "Lộc Tồn": (
        SOURCE_SUPPORTED,
        "Lộc tồn: lộc được giữ lại, tích trữ; tính bảo thủ, dè sẻn, đứng một mình (đơn thủ).",
        "Nghĩa nền bám sát 'tồn' = giữ. Mặt khó (giữ quá kỹ, ngại chia) cũng là chữ của doctrine. "
        "Điều bị mất là dữ kiện cấu trúc: Lộc Tồn LUÔN bị Kình–Đà giáp, và registry không có luật "
        "cặp nào để nói điều đó."),
    "Kình Dương": (
        PRODUCT_ABSTRACTION,
        "Kình Dương (dương nhận): hình thương, cương liệt, tranh chấp, thương tật.",
        "Doctrine nói ở mức SỰ VIỆC (thương tích, tranh chấp); product nâng lên mức CÁCH THỨC "
        "('một cạnh sắc'). Bước nâng là hợp lý và boundary đã chặn đúng chỗ. Cái mất là điều kiện: "
        "doctrine đọc Kình theo miếu/hãm, registry phát ngôn một nghĩa toàn cục — xem §MIẾU/HÃM."),
    "Đà La": (
        SOURCE_SUPPORTED,
        "Đà La: trì trệ, dây dưa, kéo dài, ám hại ngấm ngầm.",
        "'Kéo dài, vướng ở khúc giữa' là đúng chữ doctrine. Mặt thuận ('chịu được việc dai') là "
        "product: doctrine gần như không cho Đà La mặt thuận ngoài trường hợp miếu."),
    "Văn Xương": (
        SOURCE_SUPPORTED,
        "Văn Xương: văn bài, khoa giáp, giấy tờ, sự quy củ của chữ nghĩa.",
        "Phân biệt Xương = quy củ/ghi chép là phân biệt doctrine THỰC SỰ có, khác hai cặp dưới."),
    "Văn Khúc": (
        SOURCE_SUPPORTED,
        "Văn Khúc: tài hoa, khẩu tài, nghệ thuật, ứng đối.",
        "Cặp Xương–Khúc là cặp duy nhất mà differentiator của product trùng với differentiator của "
        "doctrine."),
    "Tả Phụ": (
        PRODUCT_ABSTRACTION,
        "Tả Phụ: phụ tá, trợ lực, có người giúp đỡ (cùng trường nghĩa với Hữu Bật).",
        "Nghĩa 'có người gánh bớt' là doctrine. Nhưng doctrine KHÔNG phân biệt Tả với Hữu theo "
        "kiểu 'giúp trực tiếp' vs 'thu xếp mềm' — differentiator đó là product. Xem TRACE-3."),
    "Hữu Bật": (
        PRODUCT_ABSTRACTION,
        "Hữu Bật: phụ tá, trợ lực, có người giúp đỡ (cùng trường nghĩa với Tả Phụ).",
        "Như Tả Phụ. Vế 'nhờ cách thu xếp mềm' không có căn cứ doctrine riêng."),
    "Thiên Khôi": (
        PRODUCT_ABSTRACTION,
        "Thiên Khôi: quý nhân (dương quý), được người trên nâng đỡ, khoa giáp.",
        "Nghĩa quý nhân là doctrine. Phân biệt Khôi = 'trợ duyên từ bên trên' là product."),
    "Thiên Việt": (
        PRODUCT_ABSTRACTION,
        "Thiên Việt: quý nhân (âm quý), cùng trường nghĩa với Thiên Khôi.",
        "Doctrine phân biệt Khôi/Việt theo âm–dương và ngày–đêm, KHÔNG theo 'có chủ đích' vs "
        "'bất ngờ'. 'Cửa mở bất ngờ / gặp may' là product interpretation. Xem TRACE-3."),
    "Địa Không": (
        PRODUCT_ABSTRACTION,
        "Địa Không: hư không, mưu sự bất thành, tính toán không thành hiện thực.",
        "Core là abstraction tốt. NHƯNG mặt thuận 'ít bám chấp, dám nghĩ khác' là đọc lại 空 theo "
        "nghĩa nhà Phật — doctrine Tử Vi không cho Không một mặt thuận toàn cục. Xem TRACE-1."),
    "Địa Kiếp": (
        PRODUCT_ABSTRACTION,
        "Địa Kiếp: kiếp đoạt, hao tán, mất mát trên đường.",
        "Core 'hao trên đường đi' bám sát. Mặt thuận 'bền hơn sau mỗi lần hao' là product resilience "
        "framing, không có trong nguồn. Ghi chú thêm: doctrine phát ngôn mạnh nhất về CẶP "
        "Không–Kiếp; registry công bố hai đơn tinh độc lập."),
    "Hỏa Tinh": (
        SOURCE_SUPPORTED,
        "Hỏa Tinh: bạo phát bạo tàn, tính nóng, phát nhanh tàn nhanh.",
        "'Bốc theo đợt, khởi mạnh rồi hạ' gần như là bản dịch của 'bạo phát bạo tàn'. Cái mất là "
        "cách Hỏa/Linh + Tham Lang — nội dung nặng ký nhất của doctrine về hai sao này."),
    "Linh Tinh": (
        SOURCE_SUPPORTED,
        "Linh Tinh: âm hỏa, ngấm ngầm, âm ỉ; đối lập hiển/ám với Hỏa Tinh.",
        "Phân biệt Hỏa hiển / Linh ám là phân biệt doctrine có thật, và product giữ đúng."),
    "Thiên Mã": (
        PRODUCT_ABSTRACTION,
        "Thiên Mã (dịch mã): di chuyển, bôn ba, xuất ngoại, đổi chỗ.",
        "Product CỐ Ý bỏ vế cụ thể nhất của doctrine (xuất ngoại/chuyển chỗ ở) và giữ mức trừu "
        "tượng — hướng thận trọng, đáng giữ. Chú ý mâu thuẫn nhỏ: core vẫn nói 'đổi chỗ' trong khi "
        "boundary phủ định 'chuyển chỗ ở'. Xem TRACE-4."),

    # --- B. Phụ tinh ------------------------------------------------------------------------------
    "Đào Hoa": (
        SOURCE_SUPPORTED,
        "Đào Hoa: sức hút, duyên, được ưa thích; trong nguồn thường gắn với chuyện nam nữ.",
        "Trừu tượng hoá thành 'sức hút / được để ý' là đúng và boundary chặn đúng. Riêng override "
        "trục CAREER ('cửa vào tới qua người chứ không qua hồ sơ') là product interpretation."),
    "Hồng Loan": (
        PRODUCT_ABSTRACTION,
        "Hồng Loan: hỷ sự, hôn nhân, duyên kết hợp.",
        "Product bỏ vế sự kiện (hôn sự) và giữ 'nét vui và kết nối'. Hợp lý, nhưng phần còn lại "
        "mỏng tới mức gần như không phân biệt được với Thiên Hỷ."),
    "Thiên Hỷ": (
        PRODUCT_ONLY,
        "Thiên Hỷ: tin vui, hỷ sự — trong nguồn là MỘT DẤU HIỆU SỰ KIỆN, không phải một nét tính.",
        "Product đọc thành 'khả năng hồi lại về mặt tinh thần'. Đó là một sao mới, không phải một "
        "trừu tượng hoá của sao cũ: doctrine không nói Thiên Hỷ về sức bật tinh thần."),
    "Thiên Khốc": (
        PRODUCT_ABSTRACTION,
        "Thiên Khốc: khóc lóc, bi ai, tiếng than.",
        "Nâng từ sự kiện lên sắc thái cảm xúc; boundary chặn tang sự. Đúng hướng."),
    "Thiên Hư": (
        PRODUCT_ABSTRACTION,
        "Thiên Hư: hư hao, trống rỗng, không thực.",
        "'Vỏ ngoài đủ mà lõi chưa chắc' là abstraction hợp lý. Mặt thuận 'ít tự mãn' là product."),
    "Cô Thần": (
        PRODUCT_ABSTRACTION,
        "Cô Thần: cô đơn, hình khắc lục thân — trong nguồn Việt ngữ chủ yếu luận CHO NAM MỆNH.",
        "Điều kiện giới tính bị bỏ: registry phát ngôn một nghĩa chung cho cả nam và nữ. Xem "
        "§GIỚI TÍNH."),
    "Quả Tú": (
        PRODUCT_ABSTRACTION,
        "Quả Tú: cô quả — trong nguồn Việt ngữ chủ yếu luận CHO NỮ MỆNH.",
        "Như Cô Thần: điều kiện giới tính của doctrine không tồn tại trong registry."),
    "Long Trì": (
        PRODUCT_ABSTRACTION,
        "Long Trì: quý hiển, thanh cao, khoa danh (cặp với Phượng Các).",
        "'Nề nếp, đàng hoàng' là hạ mức của 'quý hiển' — an toàn hơn nguồn, không vượt nguồn."),
    "Phượng Các": (
        PRODUCT_ABSTRACTION,
        "Phượng Các: văn vẻ, dung mạo, khoa giáp (cặp với Long Trì).",
        "Như trên. Cặp Long Trì–Phượng Các cũng bị tách thành hai đơn tinh."),
    "Hoa Cái": (
        PRODUCT_ABSTRACTION,
        "Hoa Cái: tôn quý nhưng cô cao, khác biệt với số đông.",
        "Giữ được cả hai vế quý và cô — đây là một trong những abstraction sát nhất."),
    "Kiếp Sát": (
        PRODUCT_ABSTRACTION,
        "Kiếp Sát: tai ương đến đột ngột, bị cướp đoạt.",
        "Nâng 'tai ương' thành 'độ đột ngột của cái khó' là đúng hướng. Mặt thuận 'phản ứng nhanh' "
        "là product."),
    "Phá Toái": (
        PRODUCT_ABSTRACTION,
        "Phá Toái: phá vỡ vụn vặt, việc hỏng lặt vặt.",
        "'Độ vụn của việc' bám sát chữ 'toái'."),
    "Thiên Đức": (
        SOURCE_SUPPORTED,
        "Thiên Đức: giải trừ, che chở, làm nhẹ tai ách.",
        "Boundary 'không phải một bảo đảm' là đúng mức doctrine tự đặt cho nhóm giải thần."),
    "Nguyệt Đức": (
        PRODUCT_ABSTRACTION,
        "Nguyệt Đức: cùng nhóm giải trừ với Thiên Đức, phần âm.",
        "Vế 'nét hiền / được người khác nương tay' đưa thêm màu quan hệ mà nguồn không nói; phần "
        "'có chỗ nương khi cần' thì có."),
    "Thiên Hình": (
        SOURCE_SUPPORTED,
        "Thiên Hình: hình pháp, kỷ luật, ranh giới cứng; hợp nghề luật – y – quân.",
        "Bám sát. Chú ý: vế 'hợp nghề' của doctrine là một mệnh đề THEO CUNG (Quan Lộc), và registry "
        "chỉ có role toàn cục PRESSURE — xem §ROLE."),
    "Thiên Diêu": (
        PRODUCT_ABSTRACTION,
        "Thiên Diêu: dâm dật, đa tình, xảo mị.",
        "Product hạ xuống 'mềm, khéo, nghiêng cảm tính' — giảm mạnh so với nguồn, đúng hướng an "
        "toàn. Đây là ví dụ tốt của việc trừu tượng hoá LÀM YẾU chứ không làm mạnh."),
    "Thiên Y": (
        SOURCE_SUPPORTED,
        "Thiên Y: y dược, thuốc thang, được chữa.",
        "Boundary 'không suy ra kết luận y khoa' là bắt buộc và đã có."),
    "Thiên Giải": (
        SOURCE_SUPPORTED,
        "Thiên Giải: giải trừ tai ách.",
        ""),
    "Địa Giải": (
        SOURCE_SUPPORTED,
        "Địa Giải: giải trừ tai ách từ phía hoàn cảnh.",
        "Ba sao Thiên Giải / Địa Giải / Giải Thần cùng một trường nghĩa; product tách ba nét "
        "(lối ra / hoàn cảnh nới / cường độ dịu) mà nguồn không tách."),
    "Giải Thần": (
        SOURCE_SUPPORTED,
        "Giải Thần: giải trừ tai ách.",
        "Như Địa Giải."),
    "Tam Thai": (
        PRODUCT_ABSTRACTION,
        "Tam Thai: cùng Bát Tọa làm tăng vẻ quý hiển, đài các.",
        "v1.1 — nhãn HẠ từ PRODUCT_INTERPRETATION_ONLY sau khi đọc lại. Câu cũ nói 'được nâng HƠN "
        "MỨC phần thực đang có' và rút thêm hệ quả 'phải gồng để theo cho kịp'; cả hai đã được gỡ, "
        "nên phần còn lại là chính điều doctrine nói (NÂNG) ở mức trừu tượng hơn. Xem TRACE-5."),
    "Bát Tọa": (
        PRODUCT_ABSTRACTION,
        "Bát Tọa: cùng Tam Thai, tăng vẻ quý hiển; 'tọa' = chỗ ngồi.",
        "'Bền chỗ' bám vào mặt chữ, chấp nhận được."),
    "Ân Quang": (
        PRODUCT_ONLY,
        "Ân Quang: ân điển, được ban thưởng (cặp với Thiên Quý).",
        "REGISTRY TỰ KHAI: giai đoạn S2.7 chỉ chuẩn hoá tên mã và CỐ Ý không gán nghĩa; nghĩa hiện "
        "tại được thêm sau. Đây là trường hợp product interpretation được chính code thừa nhận — "
        "nhưng trường ``doctrine`` vẫn ghi DOCTRINE_COMMON. Xem P6."),
    "Thiên Quý": (
        PRODUCT_ONLY,
        "Thiên Quý: quý nhân ban ơn (cặp với Ân Quang).",
        "Như Ân Quang, cùng ghi chú trong registry, cùng mâu thuẫn với trường ``doctrine``."),
    "Thiên Quan": (
        PRODUCT_ABSTRACTION,
        "Thiên Quan quý nhân: chức quyền, được cất nhắc.",
        "'Hợp khuôn khổ chính quy' là hạ mức của 'chức quyền'; boundary chặn chức vị. Đúng mức."),
    "Thiên Phúc": (
        PRODUCT_ABSTRACTION,
        "Thiên Phúc quý nhân: phúc lộc, giải nạn.",
        "'Nền dày ngầm, có đường xoay' là abstraction hợp lý."),
    "Thiên Trù": (
        SOURCE_SUPPORTED,
        "Thiên Trù: bếp núc, lộc ăn, đủ ăn đủ dùng.",
        "Bám sát mặt chữ."),
    "Thai Phụ": (
        PRODUCT_ABSTRACTION,
        "Thai Phụ: cùng Phong Cáo, tăng khoa danh, chức phẩm.",
        "'Chỗ dựa về danh phận' là hạ mức hợp lý."),
    "Phong Cáo": (
        PRODUCT_ABSTRACTION,
        "Phong Cáo: sắc phong, được công bố (cặp với Thai Phụ).",
        "'Được nêu tên' bám sát."),
    "Thiên Không": (
        SOURCE_PENDING,
        "Thiên Không: các nguồn Việt ngữ chia hai hướng — 'hư không, thành bại chớp nhoáng' và "
        "'hư ảo, xảo trá'. Vị trí an (trước Thái Tuế) cũng có dị bản giữa các phái.",
        "Registry vẫn công bố một nghĩa và đánh doctrine=DOCTRINE_COMMON. Đây là trường hợp DUY "
        "NHẤT trong 69 sao mà nghĩa được phát ngôn trên một nền chưa ngã ngũ. Thêm nữa nó trùng "
        "hoàn toàn ô nghĩa với Địa Không (cùng CHANGE+ATTACHMENT, cùng role, core gần như đồng "
        "nghĩa) — xem P4."),
    "Quốc Ấn": (
        SOURCE_SUPPORTED,
        "Quốc Ấn: ấn tín, quyền chức, chính danh.",
        "Bám sát; boundary chặn chức vị cụ thể."),

    # --- D. Vòng Thái Tuế -------------------------------------------------------------------------
    "Thái Tuế": (
        SOURCE_SUPPORTED,
        "Thái Tuế: chính danh, phải lên tiếng, khẩu thiệt, quan phi.",
        "Giữ cả vế chính danh và vế lời qua tiếng lại — hai vế doctrine luôn đi cùng."),
    "Thiếu Dương": (
        PRODUCT_ONLY,
        "Thiếu Dương: trong vòng Thái Tuế, nguồn Việt ngữ hầu như không gán nội dung luận giải "
        "riêng ở mức bản mệnh.",
        "'Nét sáng, hợp việc mở đầu' là do product cấp. Không sai, nhưng không có nguồn đỡ."),
    "Tang Môn": (
        PRODUCT_ABSTRACTION,
        "Tang Môn: tang chế, buồn thương.",
        "Nâng lên sắc thái; boundary chặn tang sự. Đúng hướng."),
    "Thiếu Âm": (
        PRODUCT_ONLY,
        "Thiếu Âm: như Thiếu Dương — gần như không có nội dung luận giải riêng ở mức bản mệnh.",
        "'Đi kín và chậm' là do product cấp."),
    "Quan Phù": (
        SOURCE_SUPPORTED,
        "Quan Phù: quan phi, kiện tụng, vướng giấy tờ và cửa quan.",
        "Bám sát; boundary chặn chuyện pháp lý. Nhưng chính vì nghĩa nền là THỦ TỤC – CỬA QUAN mà "
        "phép chiếu sang trục sức khoẻ hỏng nặng nhất ở đây. Xem TRACE-2."),
    "Tử Phù": (
        PRODUCT_ONLY,
        "Tử Phù: nội dung luận giải mỏng và không thống nhất trong nguồn Việt ngữ.",
        "'Nhịp khép lại của một giai đoạn' là product. Lại trùng ô nghĩa với Địa Không / Thiên "
        "Không (cùng CHANGE+ATTACHMENT, cùng PRESSURE)."),
    "Tuế Phá": (
        PRODUCT_ABSTRACTION,
        "Tuế Phá: xung với Thái Tuế — nghịch với năm, bất hoà với hoàn cảnh chung.",
        "'Lệch pha với bên ngoài' là bản dịch khá sát của 'xung Thái Tuế'."),
    "Long Đức": (
        SOURCE_SUPPORTED,
        "Long Đức: giải trừ, gặp lành.",
        ""),
    "Bạch Hổ": (
        PRODUCT_ABSTRACTION,
        "Bạch Hổ: tang thương, tai nạn, huyết quang — trong nguồn là sao SỰ KIỆN nặng.",
        "Product nâng thành 'cường độ của việc' và chặn tai nạn/thương tật ở boundary. Đây là "
        "abstraction cần thiết về mặt an toàn, nhưng cũng là khoảng cách xa nhất giữa điều nguồn "
        "nói và điều sản phẩm in."),
    "Phúc Đức (TT)": (
        SOURCE_SUPPORTED,
        "Phúc Đức (vòng Thái Tuế): phúc, được đỡ, giải trừ.",
        ""),
    "Điếu Khách": (
        PRODUCT_ABSTRACTION,
        "Điếu Khách: khách viếng tang, thị phi từ bên ngoài.",
        "'Bị kéo vào chuyện người khác' giữ vế thị phi, bỏ vế tang — hợp lý."),
    "Trực Phù": (
        PRODUCT_ONLY,
        "Trực Phù: nội dung mỏng trong nguồn Việt ngữ; thường chỉ được nêu ở mức thị phi.",
        "'Bị soi, phải trả lời' là do product cấp."),

    # --- E. Vòng Bác Sĩ ---------------------------------------------------------------------------
    "Bác Sĩ": (
        SOURCE_SUPPORTED,
        "Bác Sĩ: thông minh, học vấn, hiểu biết có bài bản (an theo Lộc Tồn).",
        ""),
    "Lực Sĩ": (
        SOURCE_SUPPORTED,
        "Lực Sĩ: sức lực, quyền lực, gánh vác.",
        ""),
    "Thanh Long": (
        PRODUCT_ABSTRACTION,
        "Thanh Long: hỷ khí, cát khánh, thăng tiến.",
        "'Đang có đà' là hạ mức của 'thăng tiến' — an toàn."),
    "Tiểu Hao": (
        SOURCE_SUPPORTED,
        "Tiểu Hao: hao nhỏ, mất vặt.",
        "Bám sát mặt chữ."),
    "Tướng Quân": (
        SOURCE_SUPPORTED,
        "Tướng Quân: uy mãnh, chủ động, cầm quân.",
        ""),
    "Tấu Thư": (
        SOURCE_SUPPORTED,
        "Tấu Thư: văn thư, tấu trình, trình bày bằng giấy tờ.",
        ""),
    "Phi Liêm": (
        SOURCE_SUPPORTED,
        "Phi Liêm: thị phi, bị nói sau lưng, khẩu thiệt.",
        "Bám sát — và vì thế phép chiếu sang trục sức khoẻ vô nghĩa. Xem P5."),
    "Hỷ Thần": (
        PRODUCT_ABSTRACTION,
        "Hỷ Thần: hỷ khí, tin vui.",
        "Nâng thành 'sắc thái tinh thần'. Trùng gần hết ô nghĩa với Thiên Hỷ."),
    "Bệnh Phù": (
        PRODUCT_ABSTRACTION,
        "Bệnh Phù: bệnh tật, ốm đau.",
        "Product chuyển 'bệnh' thành 'chỗ yếu lặp lại' và chặn kết luận y khoa. Đây là abstraction "
        "BẮT BUỘC theo product_safety, và là ví dụ mẫu mực của việc trừu tượng hoá có lý do."),
    "Đại Hao": (
        SOURCE_SUPPORTED,
        "Đại Hao: hao lớn, phá tán theo đợt.",
        ""),
    "Phục Binh": (
        PRODUCT_ABSTRACTION,
        "Phục Binh: quân mai phục — KẺ NGẦM hãm hại, tiểu nhân ám toán.",
        "ĐỔI CHỦ THỂ: doctrine nói về MỘT NGƯỜI hành động chống lại mình; product nói về TÍNH "
        "CHẤT THÔNG TIN của hoàn cảnh ('điều đáng chú ý không nằm ở chỗ nhìn thấy'). Boundary "
        "trung thực khi chặn 'bị phản bội', nhưng core đã đổi chủ ngữ chứ không chỉ trừu tượng "
        "hoá. Override trục WEALTH ('khoản không nằm trong bảng đang nhìn') là mệnh đề mới hoàn "
        "toàn. Xem TRACE-6."),
    "Quan Phủ": (
        SOURCE_SUPPORTED,
        "Quan Phủ: quan phi, kiện tụng, phải phân xử.",
        "Bám sát; cùng vấn đề chiếu trục sức khoẻ như Quan Phù."),
}

#: Fingerprints of the registry text this judgement was formed against. Regenerate with
#: ``--digests`` **only after re-reading the star that moved** — pasting a fresh digest over a
#: changed meaning is how a stale verdict survives the check that exists to catch it.
AUDITED_DIGESTS: dict[str, str] = {
    "Lộc Tồn": "4668170d2630",
    "Kình Dương": "7fcd1d91da11",
    "Đà La": "c629f142bbb0",
    "Văn Xương": "29c1a7492157",
    "Văn Khúc": "0b869b95726b",
    "Tả Phụ": "93b18049f211",
    "Hữu Bật": "f4d46eb9e2f1",
    "Thiên Khôi": "2d00feb7f7d6",
    "Thiên Việt": "4f2851541f51",
    "Địa Kiếp": "6343840c15c0",
    "Địa Không": "7d47ffd5d881",
    "Hỏa Tinh": "2d1830f37a84",
    "Linh Tinh": "854a896f5591",
    "Thiên Mã": "06c06dcc8ea1",
    "Đào Hoa": "54ce569bbbe9",
    "Hồng Loan": "9078d580c862",
    "Thiên Hỷ": "2e2cbca1bb96",
    "Thiên Khốc": "9a51d9d3f128",
    "Thiên Hư": "4030bd2d8b43",
    "Cô Thần": "632b0cdbf7ca",
    "Quả Tú": "d0541170e8e3",
    "Long Trì": "76e7eb0a2400",
    "Phượng Các": "67164e08d5a3",
    "Hoa Cái": "3de9f568f11f",
    "Kiếp Sát": "7254e3a6f1eb",
    "Phá Toái": "154cef23dbec",
    "Thiên Đức": "2a78f81bd12d",
    "Nguyệt Đức": "3f441f80b075",
    "Thiên Hình": "55cdb5be5fcf",
    "Thiên Diêu": "ea3936d95ba3",
    "Thiên Y": "9f55c78ce7e5",
    "Thiên Giải": "a7065c0bd9f1",
    "Địa Giải": "d52d247045ec",
    "Giải Thần": "2b2cd14dd97e",
    "Tam Thai": "7cd78371c526",
    "Bát Tọa": "fe29973a7e7a",
    "Ân Quang": "2bad7ad0d525",
    "Thiên Quý": "7d83f31c02bd",
    "Thiên Quan": "71256796ab3f",
    "Thiên Phúc": "292c6d76902f",
    "Thiên Trù": "60ff9ed1ed82",
    "Thai Phụ": "7026a4024bb2",
    "Phong Cáo": "6b4ebec8fbd0",
    "Thiên Không": "95fee08045cd",
    "Quốc Ấn": "87d9e6d0b43a",
    "Thái Tuế": "11db4704360d",
    "Thiếu Dương": "55ca543d74df",
    "Tang Môn": "9428c7a44671",
    "Thiếu Âm": "e74bd22c5383",
    "Quan Phù": "cb5eeeb1d400",
    "Tử Phù": "d0c52198afc6",
    "Tuế Phá": "81855829b21a",
    "Long Đức": "3adc8320751b",
    "Bạch Hổ": "61a63dd217e6",
    "Phúc Đức (TT)": "5230b81ba82f",
    "Điếu Khách": "007397bb8e6d",
    "Trực Phù": "19e04e601e42",
    "Bác Sĩ": "7c4aa1bbc490",
    "Lực Sĩ": "03cc9a712b52",
    "Thanh Long": "b925a9d100b9",
    "Tiểu Hao": "249994a7e9b5",
    "Tướng Quân": "be466b0fa849",
    "Tấu Thư": "b4ea671c243b",
    "Phi Liêm": "0b145dbadf99",
    "Hỷ Thần": "eb97ac984aa3",
    "Bệnh Phù": "e6a508ba3b7f",
    "Đại Hao": "35620fba7fdd",
    "Phục Binh": "0b6909e4e369",
    "Quan Phủ": "8f008fb72572",
}

#: The eleven §8.2 clause findings **and what v1.1 did with each**. Kept rather than deleted, because
#: a resolved finding that leaves no trace is a finding that gets re-litigated from scratch — and
#: every one of these was a *reasonable* sentence, which is exactly why it would be rewritten by
#: someone acting in good faith. The registry carries the same eleven fragments in
#: ``aux_stars.RETIRED_CLAUSES`` as a live guard; this is the record of why.
#:
#: ``action`` is one of: ``RETIRED`` (the clause is gone and the star now publishes one expression
#: side with a written reason), ``REWRITTEN`` (the sentence stayed, the unsupported step was removed)
#: or ``WITHHELD`` (the axis says nothing at all now).
RESOLVED_CLAUSE_FINDINGS: tuple[tuple[str, str, str, str], ...] = (
    ("Địa Không", "favourable", "RETIRED",
     "'nhìn thoáng, ít bám chấp, dám nghĩ khác' — đọc 空 theo nghĩa buông chấp; doctrine Tử Vi "
     "không cấp cho Địa Không một mặt thuận toàn cục. Sao nay chỉ nêu mặt khó, kèm lý do."),
    ("Địa Kiếp", "favourable", "RETIRED",
     "'quen với việc làm lại, nên bền hơn sau mỗi lần hao' — resilience framing của sản phẩm."),
    ("Kình Dương", "favourable", "RETIRED",
     "'quyết đoán, dám cắt phần thừa' — doctrine có nét này nhưng ĐIỀU KIỆN theo miếu/hãm, và "
     "engine không có bảng độ sáng cho phụ tinh. Giữ lại thay vì phát ngôn vô điều kiện; giới hạn "
     "dữ liệu được nêu thành boundary cho cả bốn sao Kình / Đà / Hỏa / Linh."),
    ("Đà La", "favourable", "RETIRED",
     "'chịu được việc dai, ít bỏ dở giữa chừng' — doctrine gần như không cho Đà La mặt thuận."),
    ("Kiếp Sát", "favourable", "RETIRED",
     "'phản ứng nhanh khi bị đặt vào thế bất ngờ' — không có trong nguồn."),
    ("Thiên Hư", "favourable", "RETIRED",
     "'biết mình còn thiếu, nên ít khi tự mãn' — suy luận đạo đức của sản phẩm."),
    ("Đào Hoa", "by_axis[CAREER]", "REWRITTEN",
     "'cửa vào thường tới qua người chứ không qua hồ sơ' là mệnh đề về cơ chế tuyển dụng. Trục "
     "Quan Lộc nay nói về mức được để ý, đúng phạm vi 'sức hút' của nguồn — và có hai vế biểu hiện "
     "viết riêng cho trục thay vì mượn bản chung."),
    ("Phục Binh", "by_axis[WEALTH]", "WITHHELD",
     "'khoản đáng chú ý thường là khoản không nằm trong bảng đang nhìn' là một mệnh đề về kế toán, "
     "đi xa hơn cả nghĩa nền vốn đã đổi chủ ngữ (TRACE-6). Trục tài chính nay im lặng."),
    ("Tam Thai", "core", "REWRITTEN",
     "'hơn mức phần thực đang có' đã gỡ khỏi core và 'phải gồng để theo cho kịp' khỏi mặt khó; "
     "nhãn cấp sao hạ xuống PRODUCT_ABSTRACTION_FROM_SOURCE."),
    ("Thiên Việt", "core", "REWRITTEN",
     "'cửa mở bất ngờ / gặp may đúng lúc' là một trường nghĩa khác. Khôi/Việt nay giữ đúng MỘT "
     "trường nghĩa quý nhân, phân biệt ở chỗ hiển và kín — tức theo dương quý / âm quý của nguồn."),
    ("Hữu Bật", "core", "REWRITTEN",
     "'nhờ cách thu xếp mềm' là differentiator do sản phẩm đặt ra. Tả/Hữu nay đọc cùng một trường "
     "nghĩa phụ tá, đúng như nguồn — Xương/Khúc vẫn là cặp duy nhất được phân biệt, vì ở đó nguồn "
     "thật sự phân biệt."),
)

#: Kept under the old name so nothing that imported it breaks, and so ``check_coverage`` can still
#: prove every named star publishes a meaning.
CLAUSE_FINDINGS: tuple[tuple[str, str, str], ...] = tuple(
    (name, field, note) for name, field, _action, note in RESOLVED_CLAUSE_FINDINGS)


# --- Mechanical findings, recomputed live -------------------------------------------------------


def speaking_stars() -> list[ax.AuxStar]:
    """The stars this registry wrote a meaning for, in engine order. Derived, never typed."""
    return [star for name in tuvi.AUX_STAR_NAMES
            if (star := ax.REGISTRY.get(name)) is not None
            and star.status in ax.SPEAKING_STATUSES and not star.owner]


def projections_for(star: ax.AuxStar) -> dict[str, object]:
    return {axis_id: ax.for_palace(star.name, palace)
            for axis_id, palace in PALACE_FOR_AXIS.items()}


def finding_expressions_are_unprojected() -> dict:
    """P1/P2 — ``favourable`` and ``difficult`` never carry a placeholder, so they never project."""
    stars = speaking_stars()
    core_ph = sum(1 for s in stars if dp.is_placeholder(s.core))
    fav_ph = sum(1 for s in stars if dp.is_placeholder(s.favourable))
    dif_ph = sum(1 for s in stars if dp.is_placeholder(s.difficult))
    invariant = 0
    for star in stars:
        readings = [r for r in projections_for(star).values() if r]
        if len({r.favourable for r in readings}) <= 1 and \
                len({r.difficult for r in readings}) <= 1:
            invariant += 1
    overrides = [(s.name, axis) for s in stars for axis, text in s.by_axis.items() if text]
    override_fixes_core_only = all(
        (r := ax.for_palace(name, PALACE_FOR_AXIS[axis])) is not None
        and r.favourable == ax.REGISTRY[name].favourable
        for name, axis in overrides)
    return {
        "total": len(stars),
        "corePlaceholder": core_ph,
        "favourablePlaceholder": fav_ph,
        "difficultPlaceholder": dif_ph,
        "expressionsDomainInvariant": invariant,
        "semanticOverrides": len(overrides),
        "overrideFixesCoreOnly": override_fixes_core_only,
    }


def finding_contract_is_noop() -> dict:
    """P3 — the dimension contract can only ever withhold on the health axis."""
    rows = {}
    for axis_id, contract in dp.DOMAIN_CONTRACTS.items():
        rows[axis_id] = {
            "relevant": len(contract.relevant_dimensions),
            "excluded": sorted(contract.excluded_dimensions),
        }
    return {"vocabularySize": len(pi.DIMENSIONS), "byAxis": rows}


def finding_semantic_resolution() -> dict:
    """P4 — how many stars are indistinguishable at the data level."""
    stars = speaking_stars()
    cells: dict[tuple, list[str]] = {}
    for star in stars:
        cells.setdefault((tuple(sorted(star.dimensions)), star.role), []).append(star.name)
    collisions = {k: v for k, v in cells.items() if len(v) > 1}
    return {
        "distinctCells": len(cells),
        "stars": len(stars),
        "collidingStars": sum(len(v) for v in collisions.values()),
        "collisions": {"+".join(k[0]) + " / " + k[1]: v for k, v in
                       sorted(collisions.items(), key=lambda kv: -len(kv[1]))},
    }


def finding_leak_guard_is_lexical() -> dict:
    """P5 — a proposition from another axis passes when it avoids the blocklisted nouns."""
    stars = speaking_stars()
    offenders = []
    for star in stars:
        reading = ax.for_palace(star.name, PALACE_FOR_AXIS[dp.AXIS_HEALTH])
        if reading is None:
            continue
        if reading.projection_kind != dp.KIND_NOUN:
            continue
        if dp.leaks(reading.core, dp.AXIS_HEALTH):
            continue
        offenders.append((star.name, reading.core))
    return {
        "healthBlocklistSize": len(dp.FOREIGN_VOCABULARY[dp.AXIS_HEALTH]),
        "nounProjectedIntoHealth": len(offenders),
        "leaksDetected": 0,
        "examples": offenders,
    }


def finding_doctrine_field_carries_nothing() -> dict:
    """P6 — every speaking star declares the same doctrine level, so the field discriminates none."""
    levels: dict[str, list[str]] = {}
    for star in speaking_stars():
        levels.setdefault(star.doctrine, []).append(star.name)
    return {level: len(names) for level, names in sorted(levels.items())}


def finding_role_tracks_the_column() -> dict:
    """The registry's headline claim, measured: a role is the cát/hung column in all but ten."""
    stars = speaking_stars()
    divergent = [(s.name, s.role, s.nature) for s in stars
                 if not ((s.role == ax.ROLE_SUPPORT and s.nature == "cát")
                         or (s.role == ax.ROLE_PRESSURE and s.nature == "hung"))]
    impossible = [(s.name, s.role, s.nature) for s in stars
                  if (s.role == ax.ROLE_SUPPORT and s.nature == "hung")
                  or (s.role == ax.ROLE_PRESSURE and s.nature == "cát")]
    return {
        "total": len(stars),
        "predictableFromColumn": len(stars) - len(divergent),
        "divergent": divergent,
        "supportThatIsHungOrPressureThatIsCat": impossible,
    }


# --- Binding the judgement to the code ----------------------------------------------------------


def check_coverage() -> list[str]:
    """The judgement covers exactly the registry's speaking set — asked of the registry, not of us."""
    problems = []
    registry_names = {star.name for star in speaking_stars()}
    judged = set(JUDGEMENT)
    for name in sorted(registry_names - judged):
        problems.append(f"UNJUDGED: {name} carries a published meaning and this audit says nothing "
                        f"about it")
    for name in sorted(judged - registry_names):
        problems.append(f"STALE: {name} is judged here but no longer publishes a meaning")
    for name, (label, proposition, _note) in sorted(JUDGEMENT.items()):
        if label not in LABELS:
            problems.append(f"BAD LABEL: {name} -> {label!r}")
        if not proposition.strip():
            problems.append(f"NO PROPOSITION: {name} is labelled without naming what the source says")
    for name, _field, _text in CLAUSE_FINDINGS:
        if name not in registry_names:
            problems.append(f"STALE CLAUSE FINDING: {name} no longer publishes a meaning")
    return problems


def check_digests() -> list[str]:
    """Every judged sentence still says what it said when it was judged."""
    problems = []
    for star in speaking_stars():
        expected = AUDITED_DIGESTS.get(star.name, "")
        if not expected:
            problems.append(f"NO FINGERPRINT: {star.name} — run with --digests and paste the result")
            continue
        actual = star_digest(star)
        if actual != expected:
            problems.append(
                f"MEANING CHANGED: {star.name} (audited {expected}, now {actual}) — the verdict "
                f"'{JUDGEMENT.get(star.name, ('?',))[0]}' was formed against different text and "
                f"must be re-read before it may be trusted")
    return problems


def check_registry_version() -> list[str]:
    if ax.REGISTRY_VERSION != AUDITED_REGISTRY_VERSION:
        return [f"REGISTRY VERSION MOVED: audited {AUDITED_REGISTRY_VERSION}, "
                f"now {ax.REGISTRY_VERSION}"]
    return []


def check_judgement_matches_registry() -> list[str]:
    """This audit's label and the registry's own ``fidelity`` field must be the same string.

    Before v1.1 the registry had nowhere to record this, so the judgement lived only here and the
    product shipped without it. Now that both exist, they are two copies of one fact — and two
    copies that are never compared are one fact and one lie waiting to happen.
    """
    problems = []
    for star in speaking_stars():
        judged = JUDGEMENT.get(star.name, ("",))[0]
        if judged and star.fidelity != judged:
            problems.append(f"FIDELITY DISAGREES: {star.name} — audit says {judged}, "
                            f"registry says {star.fidelity or '(none)'}")
        if not star.fidelity:
            problems.append(f"NO FIDELITY: {star.name} publishes a meaning without declaring how "
                            f"far it stands from the source")
    return problems


def check_v11_remedies() -> list[str]:
    """The seven findings, asserted rather than printed.

    Each line below was a *measurement* in the v1 pass and is a *requirement* now. That promotion is
    the point: a finding this tool only ever prints is a finding that can quietly come back, which
    is the exact shape of every failure this file was written about.
    """
    problems = []

    # §8.2 — the eleven clauses. The registry guards the fragments; this proves the guard runs.
    for name, _field, _action, _note in RESOLVED_CLAUSE_FINDINGS:
        if name not in ax.REGISTRY:
            problems.append(f"RESOLVED FINDING STALE: {name} is no longer in the registry")
    registry_guarded = {name for name, _fragment in ax.RETIRED_CLAUSES}
    finding_names = {name for name, _f, _a, _n in RESOLVED_CLAUSE_FINDINGS}
    if registry_guarded != finding_names:
        problems.append(f"GUARD DRIFT: registry guards {sorted(registry_guarded)}, audit resolved "
                        f"{sorted(finding_names)}")

    # P1/P2 — an axis override may no longer leave the two generic expressions to walk into the
    # domain behind it.
    for star in speaking_stars():
        for axis_id, reading in star.by_axis.items():
            if reading is None:
                continue
            projected = ax.for_palace(star.name, PALACE_FOR_AXIS[axis_id])
            if projected is None:
                continue
            if projected.favourable and projected.favourable == star.favourable:
                problems.append(f"UNPROJECTED EXPRESSION: {star.name} @ {axis_id} still prints the "
                                f"generic favourable under a rewritten core")
            if projected.difficult and projected.difficult == star.difficult:
                problems.append(f"UNPROJECTED EXPRESSION: {star.name} @ {axis_id} still prints the "
                                f"generic difficult under a rewritten core")

    # P5 — the semantic permission has to actually withhold something, or it is a field that reads
    # like a decision and does nothing, which is what ``doctrine`` used to be.
    silences = ax.projection_audit()["silenceByReason"]
    if not silences.get(ax.SILENCE_NO_PERMISSION):
        problems.append("PERMISSION IS A NO-OP: no star is withheld for lack of semantic permission")

    # P6 — doctrine must discriminate inside the speaking set.
    levels = {star.doctrine for star in speaking_stars()}
    if len(levels) < 2:
        problems.append(f"DOCTRINE IS A CONSTANT AGAIN: every speaking star declares {levels}")

    # §5.1 — the brightness limit is declared as data and rendered as a boundary, not left implicit.
    for name in ax.BRIGHTNESS_CONDITIONED:
        star = ax.REGISTRY.get(name)
        if star is None or ax.BRIGHTNESS_BOUNDARY not in star.boundaries:
            problems.append(f"BRIGHTNESS LIMIT UNSTATED: {name}")

    # §5.2 — the gender condition is applied, not merely declared.
    gendered = [s for s in speaking_stars() if s.gender]
    if len(gendered) < 2:
        problems.append("GENDER CONDITION MISSING: Cô Thần / Quả Tú still read for both charts")
    for star in gendered:
        male = ax.for_palace(star.name, "Mệnh", ax.GENDER_MALE) is not None
        female = ax.for_palace(star.name, "Mệnh", ax.GENDER_FEMALE) is not None
        if male == female:
            problems.append(f"GENDER CONDITION INERT: {star.name} reads the same for both charts")

    # §9 — role stays global. The five by-palace exceptions are expressed as axis readings, so a
    # later "role by domain" would show up here as a role that is no longer one string.
    if set(ax.ROLES) != {ax.ROLE_SUPPORT, ax.ROLE_PRESSURE, ax.ROLE_MODIFIER, ax.ROLE_CONTEXT}:
        problems.append("ROLE VOCABULARY MOVED: §9's answer was to keep four global roles")
    return problems


def summary() -> dict[str, list[str]]:
    by_label: dict[str, list[str]] = {label: [] for label in LABELS}
    for name, (label, _prop, _note) in JUDGEMENT.items():
        by_label[label].append(name)
    return by_label


def main(argv: list[str]) -> int:
    if "--digests" in argv:
        print("AUDITED_DIGESTS: dict[str, str] = {")
        for star in speaking_stars():
            print(f'    "{star.name}": "{star_digest(star)}",')
        print("}")
        return 0

    print(f"{AUDIT_ID} — registry {ax.REGISTRY_VERSION}")
    print("=" * 96)

    stars = speaking_stars()
    print(f"\nEngine places {len(tuvi.AUX_STAR_NAMES)} auxiliary stars; "
          f"{len(stars)} carry a meaning this registry wrote.\n")

    by_label = summary()
    print("Provenance of the published meaning")
    print("-" * 96)
    for label in LABELS:
        names = sorted(by_label[label])
        print(f"  {label:<34}{len(names):>3}  {', '.join(names) if names else '—'}")
    print(f"\n  clause-level product interpretation inside otherwise-supported stars: "
          f"{len(CLAUSE_FINDINGS)}")

    print("\n\nMechanical findings, recomputed from the registry")
    print("-" * 96)

    p12 = finding_expressions_are_unprojected()
    print(f"P1  placeholder present in core / favourable / difficult : "
          f"{p12['corePlaceholder']} / {p12['favourablePlaceholder']} / "
          f"{p12['difficultPlaceholder']}  of {p12['total']}")
    print(f"    stars whose two expressions are identical in every axis : "
          f"{p12['expressionsDomainInvariant']}/{p12['total']}")
    print(f"P2  semantic axis overrides                               : {p12['semanticOverrides']}"
          f" (fixes core only: {p12['overrideFixesCoreOnly']})")

    p3 = finding_contract_is_noop()
    noop = [a for a, r in p3["byAxis"].items() if not r["excluded"]]
    print(f"P3  closed dimension vocabulary                           : {p3['vocabularySize']}")
    print(f"    axes whose contract excludes nothing                  : "
          f"{len(noop)}/{len(p3['byAxis'])}  {noop}")

    p4 = finding_semantic_resolution()
    print(f"P4  distinct (dimensions, role) cells                     : {p4['distinctCells']}"
          f" for {p4['stars']} stars")
    print(f"    stars sharing a cell with another star                : {p4['collidingStars']}")
    for cell, names in list(p4["collisions"].items())[:6]:
        print(f"      {len(names)}x  {cell:<48}{', '.join(names)}")

    p5 = finding_leak_guard_is_lexical()
    print(f"P5  health-axis foreign-vocabulary blocklist              : "
          f"{p5['healthBlocklistSize']} phrases")
    print(f"    cores noun-projected into the health axis             : "
          f"{p5['nounProjectedIntoHealth']}")
    print(f"    of those, flagged by dp.leaks()                       : {p5['leaksDetected']}")

    p6 = finding_doctrine_field_carries_nothing()
    print(f"P6  doctrine levels used by the 69 published meanings     : {p6}")

    role = finding_role_tracks_the_column()
    print(f"P7  role predictable from the cát/hung column             : "
          f"{role['predictableFromColumn']}/{role['total']}")
    print(f"    cát-and-PRESSURE or hung-and-SUPPORT stars            : "
          f"{len(role['supportThatIsHungOrPressureThatIsCat'])}")

    print("\n\nWhat v1.1 did with the eleven clause findings")
    print("-" * 96)
    by_action: dict[str, list[str]] = {}
    for name, field_name, action, _note in RESOLVED_CLAUSE_FINDINGS:
        by_action.setdefault(action, []).append(f"{name}.{field_name}")
    for action in ("RETIRED", "REWRITTEN", "WITHHELD"):
        rows = by_action.get(action, [])
        print(f"  {action:<12}{len(rows):>3}  {', '.join(rows) if rows else '—'}")

    proj = ax.projection_audit()
    print(f"\n  stars carrying a semantic projection permission        : "
          f"{proj['starsWithSemanticPermission']}")
    print(f"  axis readings withheld for lack of that permission     : "
          f"{proj['silenceByReason'][ax.SILENCE_NO_PERMISSION]}")
    print(f"  axis overrides that rewrite the expressions too        : "
          f"{proj['axisOverridesRewritingExpressions']}/{proj['axisOverrides']}")
    print(f"  stars publishing one expression side, with a reason    : "
          f"{len(proj['oneSidedStars'])}  {', '.join(proj['oneSidedStars'])}")
    print(f"  stars carrying doctrine's gender condition             : "
          f"{proj['starsWithGenderCondition']}")

    print("\n\nIntegrity of this audit")
    print("-" * 96)
    problems = (check_registry_version() + check_coverage() + check_digests()
                + check_judgement_matches_registry() + check_v11_remedies())
    if problems:
        for line in problems:
            print(f"  FAIL  {line}")
        print(f"\n{len(problems)} problem(s). This audit no longer describes the code it judges.")
        return 1
    print(f"  OK  {len(JUDGEMENT)} judgements, each bound to the text it was formed against.")
    print("  OK  coverage asked of the registry, never of this file.")
    print("  OK  every remedy this audit asked for is asserted, not merely printed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
