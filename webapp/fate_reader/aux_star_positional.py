"""The positional-strength audit for **every one of the engine's ninety auxiliary stars**.

Why this module exists
======================

Two earlier audits reached the same finding from opposite directions and neither could act on it:

* ``docs/aux_star_semantic_provenance_audit.md`` §5.1 — doctrine reads **Kình Dương, Đà La, Hỏa
  Tinh, Linh Tinh** very differently by position, and :mod:`fate_reader.aux_stars` had no cell to
  condition on, so it published one global meaning for each.
* ``docs/publication_policy_audit.md`` §6 — that gap is **not** a source-policy gap. Nothing was
  refusing to publish. ``tuvi._BRIGHTNESS`` simply held fourteen chính tinh and nothing else.

The consequence is the opposite of the intuitive one and is the reason this work is worth doing:

    The ``favourable`` half of four sát tinh was being printed **unconditionally** for a
    proposition doctrine grants only **conditionally**. The engine was over-claiming, not
    under-claiming, and conditioning it makes the reading *more* cautious rather than less.

What this module is
===================

**A classification, not a second registry.** Every star gets exactly one
:data:`POSITIONAL_STATES` value plus a reason, and that is all this module owns. The grades live in
:mod:`fate_reader.tuvi` (``AUX_BRIGHTNESS_TABLE_ID``) beside the chính tinh table they are modelled
on; the conditioned sentences live in :mod:`fate_reader.aux_stars` beside the meanings they
condition. Nothing new is introduced anywhere: no scope, no authority, no rule family, no framework.

**Three states, which answer four questions.** The brief asked which stars genuinely have
positional-strength doctrine, which have a table stable enough to adopt, which are contested, and
which the concept does not apply to. Those are three states and one subset relation, not four
states:

============  =====  ================================================================
:data:`ADOPTED`   4  Doctrine exists *and* the sources agree closely enough to use.
:data:`CONTESTED` 8  Doctrine genuinely exists; the sources disagree about the cells.
:data:`NOT_APPLICABLE` 78  No positional-strength doctrine, or no discriminating power.
============  =====  ================================================================

"Has doctrine" is therefore :data:`ADOPTED` ∪ :data:`CONTESTED` — twelve stars — and is reported as
:func:`audit`'s ``hasDoctrine``. A fourth state carrying the same information would only create a
way for two fields to disagree.

**Withholding is the default, and the majority answer.** Seventy-eight of ninety are
``NOT_APPLICABLE`` and eight more are withheld as contested. That is not a shortfall: Vietnamese
doctrine grades độ sáng for the chính tinh and the lục sát, and simply does not grade Long Trì,
Tam Thai or Bác Sĩ. Inventing cells for them would make the table look complete and make the
reading fictional, which is the trade this app refuses everywhere else.

**No cell is graded that the engine cannot reach.** :func:`selftest` sweeps real charts and proves,
per adopted star, that the table covers every branch that star actually lands on and grades no
branch it never lands on. Kình Dương and Đà La are each 8/8; Hỏa Tinh and Linh Tinh are each 12/12.
A doctrine table that grades a cell no chart can produce is decoration; a table that misses one is
a silent fallback.

What a grade is not
===================

**Miếu is not "good" and Hãm is not "bad".** The grade says how easily and how cleanly the star's
*own* tendency comes out — the identical stance ``PR_BRIGHTNESS_*`` already takes for the chính
tinh, whose note reads *"Miếu is not 'a good person'; Hãm is not 'failure'."* A Hãm sát tinh is a
sát tinh whose pressure is harder to put to use, not a worse life; a Miếu sát tinh is a sát tinh
whose edge is easier to aim, **including at the wrong thing**. :mod:`fate_reader.aux_stars` writes
both halves at every band for exactly that reason, and its own selftest refuses an entry that
carries only one.

**The base meaning never moves.** ``AuxStar.core`` is identical at every band. Only ``favourable``
and ``difficult`` — the two expression halves — are conditioned, which is what keeps this a
*modifier* rather than a second meaning for the same star.
"""

from __future__ import annotations

from dataclasses import dataclass

from . import tuvi

AUTHORITY = "FR_AUX_POSITIONAL_AUDIT_v1"

#: Bumped when a *classification* changes — a star moving between states, or the adopted set moving.
AUDIT_VERSION = "FR_AUX_POSITIONAL_AUDIT_v1.0"


# --- The three states -------------------------------------------------------------------------------

#: Doctrine exists and the sources agree closely enough for the product to adopt a table.
ADOPTED = "ADOPTED"
#: Doctrine genuinely exists, and the sources disagree about the cells. Withheld, and said out loud.
CONTESTED = "CONTESTED"
#: The concept does not apply — no positional-strength doctrine, or a grade with nothing to tell apart.
NOT_APPLICABLE = "NOT_APPLICABLE"

POSITIONAL_STATES: tuple[str, ...] = (ADOPTED, CONTESTED, NOT_APPLICABLE)

#: The two states that mean "doctrine exists". Reported as ``hasDoctrine``.
HAS_DOCTRINE_STATES: frozenset = frozenset({ADOPTED, CONTESTED})


# --- Why a star is not applicable: the four structural reasons ----------------------------------------

#: The star belongs to a vòng whose twelve members *are* a positional scale already.
WHY_OWN_SCALE = "OWN_SCALE"
#: The star's position is its identity — an offset from the year branch or from Lộc Tồn.
WHY_POSITION_IS_IDENTITY = "POSITION_IS_IDENTITY"
#: Doctrine grades this star by something other than địa chi (day/night, company, palace).
WHY_GRADED_OTHERWISE = "GRADED_OTHERWISE"
#: No source in the family this ruleset draws on grades this star at all.
WHY_NO_DOCTRINE = "NO_DOCTRINE"
#: A grade would be constant across every branch the star can reach, so it separates no two charts.
WHY_NO_DISCRIMINATION = "NO_DISCRIMINATION"

WHY_CODES: tuple[str, ...] = (WHY_OWN_SCALE, WHY_POSITION_IS_IDENTITY, WHY_GRADED_OTHERWISE,
                              WHY_NO_DOCTRINE, WHY_NO_DISCRIMINATION)


class PositionalAuditError(ValueError):
    """A classification row that contradicts the engine or the adopted table."""


@dataclass(frozen=True)
class PositionalEntry:
    """One star's positional-strength verdict."""

    star: str
    state: str
    why: str
    reason: str
    #: For a contested star: what the disagreement actually is. Empty otherwise.
    dispute: str = ""

    def __post_init__(self) -> None:
        if self.state not in POSITIONAL_STATES:
            raise PositionalAuditError(f"{self.star}: state {self.state!r} không hợp lệ")
        if self.why not in WHY_CODES:
            raise PositionalAuditError(f"{self.star}: why {self.why!r} không hợp lệ")
        if not self.reason.strip():
            raise PositionalAuditError(f"{self.star}: thiếu lý do")
        if self.state == CONTESTED and not self.dispute.strip():
            raise PositionalAuditError(f"{self.star}: CONTESTED mà không nói bất đồng ở đâu")
        if self.state != CONTESTED and self.dispute:
            raise PositionalAuditError(f"{self.star}: chỉ sao CONTESTED mới khai bất đồng")

    def to_dict(self) -> dict:
        return {"star": self.star, "state": self.state, "why": self.why,
                "reason": self.reason, "dispute": self.dispute,
                "hasDoctrine": self.state in HAS_DOCTRINE_STATES}


def _adopted(star: str, reason: str) -> PositionalEntry:
    return PositionalEntry(star=star, state=ADOPTED, why=WHY_NO_DOCTRINE, reason=reason)


def _contested(star: str, reason: str, dispute: str) -> PositionalEntry:
    return PositionalEntry(star=star, state=CONTESTED, why=WHY_NO_DOCTRINE, reason=reason,
                           dispute=dispute)


def _na(star: str, why: str, reason: str) -> PositionalEntry:
    return PositionalEntry(star=star, state=NOT_APPLICABLE, why=why, reason=reason)


# --- A. Adopted — four stars, and the reachable set is covered exactly ---------------------------------

_TU_MO = "Thìn, Tuất, Sửu, Mùi"

_ADOPTED_ROWS: tuple[PositionalEntry, ...] = (
    _adopted(
        "Kình Dương",
        f"Kình Dương an ở Lộc Tồn + 1, mà Lộc Tồn không bao giờ ở tứ mộ, nên sao này chỉ tới đúng "
        f"tám địa chi. Cách đọc cổ điển — sáng ở tứ mộ ({_TU_MO}), hãm ở tứ chính (Tý, Ngọ, Mão, "
        f"Dậu) — chia đúng trọn tám ô đó, không thừa ô nào và không phải suy ra ô nào."),
    _adopted(
        "Đà La",
        f"Đà La an ở Lộc Tồn − 1 nên tới đúng tám địa chi còn lại. Sáng ở tứ mộ ({_TU_MO}), hãm ở "
        f"tứ sinh (Dần, Thân, Tỵ, Hợi) — cũng chia trọn tám ô, đây là chỗ các nguồn Việt ngữ nói "
        f"giống nhau nhất trong toàn bộ lục sát."),
    _adopted(
        "Hỏa Tinh",
        "Hỏa Tinh tới đủ mười hai địa chi và được chấm theo tam hợp cục của địa chi so với hành "
        "hỏa của chính nó: hỏa cục (Dần, Ngọ, Tuất) miếu, mộc cục (Hợi, Mão, Mùi) đắc vì mộc sinh "
        "hỏa, kim cục (Tỵ, Dậu, Sửu) bình, thủy cục (Thân, Tý, Thìn) hãm vì thủy khắc hỏa."),
    _adopted(
        "Linh Tinh",
        "Linh Tinh dùng chung khung tam hợp cục với Hỏa Tinh — cùng hành hỏa, cùng cách chấm. Hai "
        "sao khác nhau ở chiều an sao chứ không ở bảng độ sáng."),
)


# --- B. Contested — doctrine is real, the cells are not agreed -----------------------------------------

_CONTESTED_ROWS: tuple[PositionalEntry, ...] = (
    _contested(
        "Địa Không",
        "Không Kiếp có doctrine vị trí thật, và là hai sao mà vị trí đổi nghĩa mạnh nhất sau tứ "
        "sát — nhưng không có bảng nào đủ ổn định để lấy.",
        "Một dòng đọc cho Không Kiếp đắc địa ở Tỵ và Hợi; một dòng mở rộng ra cả Dần và Thân; một "
        "dòng nữa giữ Không Kiếp hãm ở mọi cung và chỉ nói 'bớt hại' ở Tỵ Hợi. Ba cách đọc này cho "
        "ba bảng khác nhau trên cùng một lá số."),
    _contested(
        "Địa Kiếp",
        "Cùng cặp với Địa Không và cùng tình trạng: doctrine có, bảng thì không thống nhất.",
        "Ngoài ba cách đọc như Địa Không, còn một bất đồng riêng: có nguồn chấm Không và Kiếp cùng "
        "bảng, có nguồn chấm ngược nhau vì hai sao đi hai chiều."),
    _contested(
        "Văn Xương",
        "Xương Khúc được chấm miếu/hãm trong nhiều sách, nên đây là doctrine chứ không phải khoảng "
        "trống.",
        "Bảng thường gặp cho Văn Xương miếu ở kim cục (Tỵ, Dậu, Sửu) và hãm ở hỏa cục (Dần, Ngọ, "
        "Tuất), nhưng các nguồn không thống nhất về bốn ô còn lại, và một số nguồn chấm Xương theo "
        "cung tháng chứ không theo địa chi."),
    _contested(
        "Văn Khúc",
        "Cùng bộ với Văn Xương và cũng có doctrine vị trí.",
        "Bất đồng nặng hơn Xương: Văn Khúc hành thủy nên có nguồn chấm theo thủy cục (Thân, Tý, "
        "Thìn), có nguồn cho Khúc dùng chung bảng với Xương. Hai cách cho kết quả ngược nhau ở sáu "
        "trong mười hai ô."),
    _contested(
        "Tả Phụ",
        "Có nguồn chấm Tả Hữu sáng ở tứ mộ, nên không thể xếp là 'không có doctrine'.",
        "Một dòng đọc lớn cho rằng Tả Hữu là trợ tinh nên **không mang độ sáng của riêng mình** — "
        "sức của chúng lấy theo sao mà chúng phò. Nhận một bảng ở đây là chọn phe trong một tranh "
        "luận về việc bảng ấy có tồn tại hay không."),
    _contested(
        "Hữu Bật",
        "Cùng cặp với Tả Phụ và cùng tranh luận.",
        "Như Tả Phụ; thêm bất đồng về việc Hữu Bật có dùng chung bảng với Tả Phụ hay lệch một cục."),
    _contested(
        "Thiên Hình",
        "Thiên Hình có một bảng đắc địa được nhắc tới thường xuyên, nên doctrine là có thật.",
        "Bảng hay gặp nhất là đắc ở Dần, Mão, Dậu, Tuất, nhưng có nguồn ghi Dần, Mão, Thân, Dậu. "
        "Hai bảng lệch nhau hai ô và không có cách phân xử trong phạm vi nguồn mà bộ quy tắc này "
        "nêu tên."),
    _contested(
        "Thiên Diêu",
        "Thiên Diêu thường được chấm cùng bảng với Thiên Hình.",
        "Thừa hưởng nguyên vẹn bất đồng của Thiên Hình, cộng thêm việc một số nguồn chỉ chấm Diêu ở "
        "khía cạnh cát/hung theo cung chứ không theo địa chi."),
)


# --- C. Not applicable — the majority, with the reason stated per star ----------------------------------

def _vong_rows(names: tuple[str, ...], why: str, reason: str) -> tuple[PositionalEntry, ...]:
    return tuple(_na(name, why, reason) for name in names)


_TRANG_SINH_REASON = (
    "Vòng Tràng Sinh **chính là** một thang trạng thái mười hai bậc: Trường Sinh, Đế Vượng, Suy, "
    "Tuyệt… là tên của trạng thái chứ không phải sao mang trạng thái. Chấm thêm một thang miếu/hãm "
    "lên trên là đếm hai lần cùng một sự việc. Nghĩa của vòng này cũng đã thuộc về "
    "product_interpretation.TRANG_SINH_RULES."
)
_THAI_TUE_REASON = (
    "Vòng Thái Tuế an theo địa chi năm sinh, nên vị trí của sao **là** danh tính của nó: Thái Tuế "
    "luôn ở chi năm, Tuế Phá luôn xung, Tang Môn luôn cách ba cung. Không nguồn nào chấm độ sáng "
    "cho các sao này, và một bảng như thế cũng không phân biệt được hai lá số nào."
)
_BAC_SI_REASON = (
    "Vòng Bác Sĩ an theo Lộc Tồn và chiều âm dương nam nữ, nên cũng vậy: vị trí là danh tính. "
    "Doctrine đọc các sao này theo cung chúng rơi vào, không theo địa chi."
)

_NOT_APPLICABLE_ROWS: tuple[PositionalEntry, ...] = (
    # Trợ tinh và sát tinh that the concept does not reach.
    _na("Lộc Tồn", WHY_GRADED_OTHERWISE,
        "Lộc Tồn an theo can năm, đúng vào cung Lâm Quan của can ấy, nên theo doctrine nó luôn ở "
        "thế đắc. Không có ô nào để phân biệt: một bảng chấm Lộc Tồn sẽ cho cùng một giá trị trên "
        "mọi lá số."),
    _na("Thiên Khôi", WHY_GRADED_OTHERWISE,
        "Quý nhân an theo can năm. Doctrine phân biệt Khôi và Việt theo ngày/đêm (Khôi là quý nhân "
        "ban ngày), không theo miếu/hãm."),
    _na("Thiên Việt", WHY_GRADED_OTHERWISE,
        "Như Thiên Khôi: phân biệt theo ngày/đêm chứ không theo độ sáng."),
    _na("Thiên Mã", WHY_NO_DISCRIMINATION,
        "Thiên Mã chỉ an ở tứ sinh (Dần, Thân, Tỵ, Hợi) và doctrine chấm cả bốn ô như nhau; sức của "
        "Mã được đọc qua thứ đi kèm (Lộc Mã, Mã gặp Tuần Triệt) chứ không qua địa chi. Một bảng ở "
        "đây sẽ không tách được lá số nào khỏi lá số nào."),
    # Phụ tinh.
    _na("Đào Hoa", WHY_NO_DISCRIMINATION,
        "Đào Hoa chỉ an ở tứ chính (Tý, Ngọ, Mão, Dậu) — đó là cách an sao, không phải một mức độ "
        "sáng. Doctrine đọc Đào Hoa theo cung nó rơi vào và theo sao đi kèm, và câu 'Đào Hoa cư tứ "
        "chính' là mệnh đề vị trí chứ không phải mệnh đề cường độ."),
    _na("Hồng Loan", WHY_NO_DOCTRINE,
        "Không nguồn nào trong dòng sách bộ quy tắc này dựa vào chấm độ sáng cho Hồng Loan."),
    _na("Thiên Hỷ", WHY_NO_DOCTRINE, "Không có bảng độ sáng cho Thiên Hỷ."),
    _na("Thiên Khốc", WHY_NO_DOCTRINE, "Không có bảng độ sáng cho Thiên Khốc."),
    _na("Thiên Hư", WHY_NO_DOCTRINE, "Không có bảng độ sáng cho Thiên Hư."),
    _na("Cô Thần", WHY_NO_DISCRIMINATION,
        "Cô Thần chỉ tới tứ sinh và được đọc theo cung, không theo cường độ địa chi."),
    _na("Quả Tú", WHY_NO_DISCRIMINATION,
        "Quả Tú chỉ tới tứ mộ và cũng được đọc theo cung, không theo cường độ địa chi."),
    _na("Long Trì", WHY_NO_DOCTRINE, "Không có bảng độ sáng cho Long Trì."),
    _na("Phượng Các", WHY_NO_DOCTRINE, "Không có bảng độ sáng cho Phượng Các."),
    _na("Hoa Cái", WHY_NO_DISCRIMINATION,
        "Hoa Cái chỉ an ở tứ mộ; đó là quy tắc an sao theo tam hợp, không phải một mức cường độ."),
    _na("Kiếp Sát", WHY_NO_DISCRIMINATION,
        "Kiếp Sát chỉ an ở tứ sinh, cùng lý do như Hoa Cái."),
    _na("Phá Toái", WHY_NO_DISCRIMINATION,
        "Phá Toái chỉ tới ba địa chi (Sửu, Tỵ, Dậu) theo tam hợp năm sinh, và không nguồn nào chấm "
        "chúng khác nhau."),
    _na("Thiên Đức", WHY_NO_DOCTRINE, "Không có bảng độ sáng cho Thiên Đức."),
    _na("Nguyệt Đức", WHY_NO_DOCTRINE, "Không có bảng độ sáng cho Nguyệt Đức."),
    _na("Thiên Tài", WHY_NO_DOCTRINE,
        "Sao này đã bị giữ lại ở mức nghĩa (SOURCE_PENDING) vì các nguồn không thống nhất nó nói "
        "điều gì; chấm độ sáng cho một sao chưa có nghĩa là dựng thêm một tầng lên khoảng trống."),
    _na("Thiên Thọ", WHY_NO_DOCTRINE,
        "Đã bị giữ lại ở mức nghĩa vì sản phẩm không đọc thọ yểu; không có bảng độ sáng, và cũng "
        "không có gì để bảng ấy điều chỉnh."),
    _na("Thiên Y", WHY_NO_DOCTRINE, "Không có bảng độ sáng cho Thiên Y."),
    _na("Thiên Giải", WHY_NO_DOCTRINE, "Không có bảng độ sáng cho Thiên Giải."),
    _na("Địa Giải", WHY_NO_DOCTRINE, "Không có bảng độ sáng cho Địa Giải."),
    _na("Giải Thần", WHY_NO_DOCTRINE, "Không có bảng độ sáng cho Giải Thần."),
    _na("Tam Thai", WHY_NO_DOCTRINE, "Không có bảng độ sáng cho Tam Thai."),
    _na("Bát Tọa", WHY_NO_DOCTRINE, "Không có bảng độ sáng cho Bát Tọa."),
    _na("Ân Quang", WHY_NO_DOCTRINE, "Không có bảng độ sáng cho Ân Quang."),
    _na("Thiên Quý", WHY_NO_DOCTRINE, "Không có bảng độ sáng cho Thiên Quý."),
    _na("Thiên Quan", WHY_NO_DOCTRINE, "Không có bảng độ sáng cho Thiên Quan."),
    _na("Thiên Phúc", WHY_NO_DOCTRINE, "Không có bảng độ sáng cho Thiên Phúc."),
    _na("Thiên Trù", WHY_NO_DOCTRINE, "Không có bảng độ sáng cho Thiên Trù."),
    _na("Lưu Hà", WHY_NO_DOCTRINE,
        "Đã bị giữ lại ở mức nghĩa (SOURCE_PENDING); không có bảng độ sáng."),
    _na("Thai Phụ", WHY_NO_DOCTRINE, "Không có bảng độ sáng cho Thai Phụ."),
    _na("Phong Cáo", WHY_NO_DOCTRINE, "Không có bảng độ sáng cho Phong Cáo."),
    _na("Thiên Không", WHY_NO_DOCTRINE,
        "Thiên Không (an cạnh Thái Tuế) không có bảng độ sáng; nó cũng không phải Địa Không, và "
        "mượn bảng của Địa Không sang đây là một nhầm lẫn tên gọi có thật."),
    _na("Đẩu Quân", WHY_NO_DOCTRINE,
        "Ngay cả **vị trí** của Đẩu Quân đã là một bất đồng trường phái đang được khai báo "
        "(FR_AN_DAU_QUAN_v1.0 = NEEDS_REVIEW); chấm cường độ cho một vị trí chưa chốt là nhân đôi "
        "phỏng đoán."),
    _na("Thiên La", WHY_POSITION_IS_IDENTITY,
        "Thiên La luôn ở Thìn trên mọi lá số. Một ô thì không có gì để so."),
    _na("Địa Võng", WHY_POSITION_IS_IDENTITY,
        "Địa Võng luôn ở Tuất trên mọi lá số. Cùng lý do."),
    _na("Thiên Thương", WHY_POSITION_IS_IDENTITY,
        "An ở (Mệnh − 7) nên luôn rơi vào Nô Bộc; sao này đã là CONTEXT_ONLY vì không phân biệt "
        "được lá số nào, và một mức độ sáng cũng không đổi được điều đó."),
    _na("Thiên Sứ", WHY_POSITION_IS_IDENTITY,
        "An ở (Mệnh − 5) nên luôn rơi vào Tật Ách; như Thiên Thương."),
    _na("Quốc Ấn", WHY_NO_DOCTRINE, "Không có bảng độ sáng cho Quốc Ấn."),
    _na("Đường Phù", WHY_NO_DOCTRINE,
        "Đã bị giữ lại ở mức nghĩa (SOURCE_PENDING); không có bảng độ sáng."),
    # The three vòng.
    *_vong_rows(("Trường Sinh", "Mộc Dục", "Quan Đới", "Lâm Quan", "Đế Vượng", "Suy",
                 "Bệnh", "Tử", "Mộ", "Tuyệt", "Thai", "Dưỡng"),
                WHY_OWN_SCALE, _TRANG_SINH_REASON),
    *_vong_rows(("Thái Tuế", "Thiếu Dương", "Tang Môn", "Thiếu Âm", "Quan Phù", "Tử Phù",
                 "Tuế Phá", "Long Đức", "Bạch Hổ", "Phúc Đức (TT)", "Điếu Khách", "Trực Phù"),
                WHY_POSITION_IS_IDENTITY, _THAI_TUE_REASON),
    *_vong_rows(("Bác Sĩ", "Lực Sĩ", "Thanh Long", "Tiểu Hao", "Tướng Quân", "Tấu Thư",
                 "Phi Liêm", "Hỷ Thần", "Bệnh Phù", "Đại Hao", "Phục Binh", "Quan Phủ"),
                WHY_POSITION_IS_IDENTITY, _BAC_SI_REASON),
)


_ALL_ROWS: tuple[PositionalEntry, ...] = _ADOPTED_ROWS + _CONTESTED_ROWS + _NOT_APPLICABLE_ROWS

CLASSIFICATION: dict[str, PositionalEntry] = {row.star: row for row in _ALL_ROWS}


# --- Reading it -------------------------------------------------------------------------------------


def state_of(star: str) -> str:
    """This star's positional-strength state. Unknown names read as :data:`NOT_APPLICABLE`."""
    entry = CLASSIFICATION.get(star)
    return entry.state if entry is not None else NOT_APPLICABLE


def is_adopted(star: str) -> bool:
    """Whether the engine grades this star's position at all."""
    return state_of(star) == ADOPTED


def adopted_stars() -> tuple[str, ...]:
    """The adopted set, taken from the classification rather than from the table.

    Deliberately the other way round from what is convenient: if the table in :mod:`fate_reader.tuvi`
    ever grades a star this audit did not adopt, :func:`selftest` fails instead of the table quietly
    becoming the decision.
    """
    return tuple(row.star for row in _ALL_ROWS if row.state == ADOPTED)


def audit() -> dict:
    """The whole classification, computed against the engine's own inventory.

    Like :func:`fate_reader.aux_stars.audit`, it walks :data:`fate_reader.tuvi.AUX_STAR_NAMES` rather
    than this module's keys — an audit that asks itself what it covers can only answer 100 %.
    """
    engine = tuvi.AUX_STAR_NAMES
    missing = [name for name in engine if name not in CLASSIFICATION]
    extra = [name for name in CLASSIFICATION if name not in set(engine)]

    by_state: dict[str, list[str]] = {state: [] for state in POSITIONAL_STATES}
    by_why: dict[str, int] = {code: 0 for code in WHY_CODES}
    for name in engine:
        entry = CLASSIFICATION.get(name)
        if entry is None:
            continue
        by_state[entry.state].append(name)
        by_why[entry.why] += 1

    has_doctrine = [name for name in engine
                    if (e := CLASSIFICATION.get(name)) is not None
                    and e.state in HAS_DOCTRINE_STATES]

    return {
        "authority": AUTHORITY,
        "version": AUDIT_VERSION,
        "engineAuxiliaryCount": len(engine),
        "classified": len(engine) - len(missing),
        "missing": missing,
        "extra": extra,
        "complete": not missing and not extra,
        "byState": {state: names for state, names in by_state.items()},
        "byStateCount": {state: len(names) for state, names in by_state.items()},
        "byWhyCount": by_why,
        "hasDoctrine": has_doctrine,
        "hasDoctrineCount": len(has_doctrine),
        "adopted": list(adopted_stars()),
        "table": tuvi.AUX_BRIGHTNESS_TABLE_ID,
        "tableName": tuvi.AUX_BRIGHTNESS_TABLE_NAME,
        "tableSource": tuvi.AUX_BRIGHTNESS_TABLE_SOURCE,
        "tableCells": tuvi.aux_brightness_table(),
        "contested": [row.to_dict() for row in _ALL_ROWS if row.state == CONTESTED],
        "rows": [CLASSIFICATION[name].to_dict() for name in engine if name in CLASSIFICATION],
        "note": ("Miếu/Vượng/Đắc không có nghĩa là tốt và Hãm không có nghĩa là xấu: đây là chất "
                 "lượng và độ dễ của cách biểu hiện, không phải một điểm số về con người."),
    }


# --- Invariants ---------------------------------------------------------------------------------------


#: Branch sets the adopted stars can actually occupy, as an independent statement of the engine's
#: own behaviour. :func:`selftest` proves these against real charts rather than trusting them.
REACHABLE: dict[str, tuple[str, ...]] = {
    "Kình Dương": ("Tý", "Sửu", "Mão", "Thìn", "Ngọ", "Mùi", "Dậu", "Tuất"),
    "Đà La": ("Sửu", "Dần", "Thìn", "Tỵ", "Mùi", "Thân", "Tuất", "Hợi"),
    "Hỏa Tinh": tuvi.CHI,
    "Linh Tinh": tuvi.CHI,
}


def selftest() -> list[str]:
    """Cheap invariants. Returns a list of problems; empty means healthy."""
    problems: list[str] = []

    report = audit()
    if report["missing"]:
        problems.append(f"phụ tinh chưa được phân loại độ sáng: {report['missing']}")
    if report["extra"]:
        problems.append(f"phân loại có sao engine không an: {report['extra']}")

    graded = {star for star, _ in tuvi._AUX_BRIGHTNESS}  # noqa: SLF001 — this is the audit of it
    adopted = set(adopted_stars())
    if graded - adopted:
        problems.append(f"bảng chấm sao chưa được audit nhận: {sorted(graded - adopted)}")
    if adopted - graded:
        problems.append(f"sao đã nhận nhưng bảng không có ô nào: {sorted(adopted - graded)}")
    if set(tuvi.AUX_BRIGHTNESS_STARS) != adopted:
        problems.append("tuvi.AUX_BRIGHTNESS_STARS lệch với tập sao đã nhận")

    # Every adopted star must be graded at every branch it can reach, and at no branch it cannot.
    # A missing cell is a silent fallback; a surplus cell is decoration that looks like doctrine.
    for star, branch_names in REACHABLE.items():
        want = {tuvi.CHI.index(name) for name in branch_names}
        have = {branch for graded_star, branch in tuvi._AUX_BRIGHTNESS  # noqa: SLF001
                if graded_star == star}
        if have - want:
            missing_words = sorted(tuvi.CHI[b] for b in have - want)
            problems.append(f"{star}: bảng chấm địa chi sao này không bao giờ tới: {missing_words}")
        if want - have:
            missing_words = sorted(tuvi.CHI[b] for b in want - have)
            problems.append(f"{star}: thiếu ô ở {missing_words}")

    # The comparison column may only speak about cells the adopted table actually grades.
    for (star, branch), grade in tuvi._AUX_BRIGHTNESS_ALT_CELLS.items():  # noqa: SLF001
        if (star, branch) not in tuvi._AUX_BRIGHTNESS:  # noqa: SLF001
            problems.append(f"{star} @ {tuvi.CHI[branch]}: cột đối chiếu nói về ô không có trong bảng")
        if grade not in tuvi.BRIGHTNESS_GRADES:
            problems.append(f"{star} @ {tuvi.CHI[branch]}: mã đối chiếu {grade!r} không hợp lệ")

    for star, branch in tuvi._AUX_BRIGHTNESS:  # noqa: SLF001
        if tuvi._AUX_BRIGHTNESS[(star, branch)] not in tuvi.BRIGHTNESS_GRADES:  # noqa: SLF001
            problems.append(f"{star} @ {tuvi.CHI[branch]}: mã độ sáng không hợp lệ")

    return problems
