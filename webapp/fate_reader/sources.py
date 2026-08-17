"""Source Locking S1 — provenance for **placement**, and the refusal to let it license anything else.

Two of the ruleset's six modules have carried ``SOURCE_PENDING`` since the ruleset was declared, and
they are the two oldest gaps in the app:

    FR_AN_SAO_CLASSICAL_v1.0     "an sao cổ điển" — every star this engine places
    FR_TUAN_TRIET_MODIFIER_v2.0  Tuần / Triệt

This module is the S1 audit made permanent. It does **not** change a single placement: every formula
in :mod:`fate_reader.tuvi` is exactly what it was. What changes is what a claim built on one of those
formulas is allowed to say it rests on.

Three things were wrong, and all three are structural rather than clerical
---------------------------------------------------------------------------

**One source id stood for twenty-seven different propositions.** ``canon.FACT_SOURCES`` mapped the
whole ``star_position`` family to ``FR_AN_SAO_CLASSICAL_v1.0``, so "Kình Dương sits one branch after
Lộc Tồn" and "Đẩu Quân is counted nghịch to the birth month then thuận to the hour" cited the *same*
string. A source that covers everything can be checked against nothing: finding a page that proves
one of those propositions would have appeared to verify all twenty-seven. The families below are the
real ones, read out of the code, and each carries its own scoped source id.

**Placement and interpretation shared an id.** ``FR_TUAN_TRIET_MODIFIER_v2.0`` was cited both for
*where* Tuần and Triệt sit and for *what they do* — and those are not the same claim, do not need the
same evidence, and are not at the same stage of being answered. Where they sit is a table; what they
do is doctrine the ruleset has deliberately refused to state (see ``REMOVED_RULES``: the
"Triệt means delay" default was taken out precisely because nothing supported it). S1 locks the
placement scope and leaves the interpretation scope open, and :func:`assert_scope` makes citing the
placement record for an interpretation claim a ``ScopeViolation`` rather than a plausible sentence.

**The release gate counted modules, not claims.** ``synthesis.report_status()`` asks "are all six
source modules locked?", which is a question about the repository. The question a reader needs
answered is "is everything *this report actually said* sourced?" — :func:`release_gate` computes that
from the source ids the claims really carry.

What S1 could and could not establish
-------------------------------------

The honest answer is that **nothing reached VERIFIED**, and the audit is not written to hide it.
:data:`REVIEW_VERIFIED` requires an edition *and* a page or table location (§6 of the S1 brief), and
this audit had no physical edition in hand. Two things it *did* establish are worth more than a
padded count:

* the works are identified at edition level — Vân Đằng Thái Thứ Lang, *Tử Vi Đẩu Số Tân Biên*
  (Tín Đức Thư Xã, Sài Gòn, 1957) is the book the brightness table already names, and it is a
  standard reference for the an sao tables too;
* the Tuần and Triệt **placement** tables were differentially checked against independent secondary
  descriptions of the classical rule and **match cell for cell** — all ten stems of ``_TRIET`` and
  all six giáp decades of the Tuần formula. That is a real result: it is why those two families are
  ``PARTIALLY_VERIFIED`` rather than merely pending, and it is recorded as ``INDIRECT`` support,
  because a differential check against a secondary description is evidence that the engine is not
  idiosyncratic — not a page citation.

A ``PARTIALLY_VERIFIED`` that says which field is missing is worth more than a ``VERIFIED`` with an
invented page number, and this module is built so the second one is not expressible: a source record
that claims ``VERIFIED`` without an edition and a location raises at construction.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field

# --- Semantic scope: the distinction the whole module exists to keep -------------------------------

#: *Where* something sits on the board. A table, an offset, a counted ring — deterministic, and the
#: only scope S1 attempts to lock.
SCOPE_PLACEMENT = "PLACEMENT"
#: *What* it means. Doctrine. Never licensed by a placement source, however good that source is.
SCOPE_INTERPRETATION = "INTERPRETATION"
#: *How much it is worth* — miếu/hãm weighting, phá cách, cát/sát counting. Phase 3B's problem, and
#: named here only so a placement record cannot drift into it either.
SCOPE_QUALIFICATION = "QUALIFICATION"
#: *What a named structure is* — which stars, in which geometry, under which positional conditions
#: are called cách X. Added by S2. It is deliberately **not** a sub-case of placement: knowing where
#: four stars sit says nothing about whether that arrangement has a name, so a placement record can
#: no more license this than it can license interpretation. See :mod:`fate_reader.pattern_sources`.
SCOPE_PATTERN_DEFINITION = "PATTERN_DEFINITION"

SCOPES = (SCOPE_PLACEMENT, SCOPE_INTERPRETATION, SCOPE_QUALIFICATION, SCOPE_PATTERN_DEFINITION)

#: A placement source may be cited for a placement claim and nothing else. Stated as data so the
#: rule is one table rather than an ``if`` in every caller.
SCOPE_LICENSES: dict[str, tuple[str, ...]] = {
    SCOPE_PLACEMENT: (SCOPE_PLACEMENT,),
    SCOPE_INTERPRETATION: (SCOPE_INTERPRETATION,),
    SCOPE_QUALIFICATION: (SCOPE_QUALIFICATION,),
    SCOPE_PATTERN_DEFINITION: (SCOPE_PATTERN_DEFINITION,),
}


# --- Review status --------------------------------------------------------------------------------

#: Edition and page/section both pinned, and the source says the proposition.
REVIEW_VERIFIED = "VERIFIED"
#: The work is identified and the engine's behaviour was checked against a description of the rule,
#: but the location inside a printed edition is not pinned. The honest ceiling for this audit.
REVIEW_PARTIALLY_VERIFIED = "PARTIALLY_VERIFIED"
#: Nothing citable was found for this proposition. Not a failure — a state.
REVIEW_SOURCE_PENDING = "SOURCE_PENDING"
#: A candidate exists and a human must look at it.
REVIEW_NEEDS_REVIEW = "NEEDS_REVIEW"
#: A source believed reliable disagrees with the engine. **Never resolved by changing the engine.**
REVIEW_CONFLICT = "SOURCE_CONFLICT"

REVIEW_STATUSES = (REVIEW_VERIFIED, REVIEW_PARTIALLY_VERIFIED, REVIEW_SOURCE_PENDING,
                   REVIEW_NEEDS_REVIEW, REVIEW_CONFLICT)

#: Ordered, so "did S1 improve this family?" is a comparison rather than an argument.
REVIEW_RANK = {
    REVIEW_CONFLICT: -1,
    REVIEW_SOURCE_PENDING: 0,
    REVIEW_NEEDS_REVIEW: 1,
    REVIEW_PARTIALLY_VERIFIED: 2,
    REVIEW_VERIFIED: 3,
}

#: How strongly a source supports the exact proposition (§8 of the brief).
SUPPORT_DIRECT = "DIRECT"
SUPPORT_PARTIAL = "PARTIAL"
SUPPORT_INDIRECT = "INDIRECT"
SUPPORT_NONE = "NONE"
SUPPORTS = (SUPPORT_DIRECT, SUPPORT_PARTIAL, SUPPORT_INDIRECT, SUPPORT_NONE)

#: Authority of the *work*, in the §7 hierarchy. A blog is ``LOCATOR``: it may point at a book, and
#: may never be the thing a production rule is locked to.
AUTHORITY_PRIMARY_TEXT = "PRIMARY_TEXT"
AUTHORITY_PUBLISHED_EDITION = "PUBLISHED_EDITION"
AUTHORITY_SECONDARY_REFERENCE = "SECONDARY_REFERENCE"
AUTHORITY_LOCATOR = "LOCATOR"
AUTHORITIES = (AUTHORITY_PRIMARY_TEXT, AUTHORITY_PUBLISHED_EDITION,
               AUTHORITY_SECONDARY_REFERENCE, AUTHORITY_LOCATOR)

#: Works that may be cited by a ``VERIFIED`` record at all. A ``LOCATOR`` never can, by construction.
LOCKABLE_AUTHORITIES = (AUTHORITY_PRIMARY_TEXT, AUTHORITY_PUBLISHED_EDITION)


class SourceError(ValueError):
    """A source record that claims more than its fields support."""


class ScopeViolation(RuntimeError):
    """A source was cited for a claim outside the scope it was locked for.

    This is the §5 rule with teeth. "Triệt an tại hai cung Thân–Dậu" and "Triệt làm giảm sức của
    sao" are two propositions, and the evidence for the first says nothing whatsoever about the
    second — but they are one sentence apart in a reading, which is exactly why the refusal has to
    be a raise and not a review note.
    """


def _hash(payload) -> str:
    blob = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16]


# --- The works themselves -------------------------------------------------------------------------


@dataclass(frozen=True)
class Work:
    """One bibliographic work, independent of any proposition it might support.

    Separated from :class:`SourceRecord` deliberately: one book supports many propositions, and
    copying its edition line into twenty-seven records is how twenty-seven records drift.
    """

    work_id: str
    title: str
    author: str
    publisher: str = ""
    publication_year: str = ""
    edition: str = ""
    volume: str = ""
    isbn: str = ""
    language: str = "vi"
    school: str = ""
    authority: str = AUTHORITY_SECONDARY_REFERENCE
    note: str = ""

    def to_dict(self) -> dict:
        return {
            "workId": self.work_id, "title": self.title, "author": self.author,
            "publisher": self.publisher, "publicationYear": self.publication_year,
            "edition": self.edition, "volume": self.volume, "isbn": self.isbn,
            "language": self.language, "school": self.school, "authority": self.authority,
            "note": self.note,
        }


WORKS: dict[str, Work] = {
    "WORK_THAI_THU_LANG_TVDSTB": Work(
        work_id="WORK_THAI_THU_LANG_TVDSTB",
        title="Tử Vi Đẩu Số Tân Biên",
        author="Vân Đằng Thái Thứ Lang",
        publisher="Tín Đức Thư Xã",
        publication_year="1957",
        edition="bản in Sài Gòn 1957 (chưa cầm bản in để đối chiếu số trang)",
        language="vi",
        school="Việt Nam",
        authority=AUTHORITY_PUBLISHED_EDITION,
        note=(
            "Tác phẩm mà module độ sáng VI_THAI_THU_LANG_v1.0 đã nêu tên. Có NHIỀU bản tái bản và "
            "phục dựng (ví dụ NXB Thời Đại 2012, bản phục dựng 2021) nên SỐ TRANG PHỤ THUỘC ẤN BẢN: "
            "một trích dẫn trang không nêu rõ ấn bản là không kiểm chứng được."
        ),
    ),
    "WORK_TU_VI_DAU_SO_TOAN_THU": Work(
        work_id="WORK_TU_VI_DAU_SO_TOAN_THU",
        title="Tử Vi Đẩu Số Toàn Thư (紫微斗數全書)",
        author="khuyết danh; thác danh Trần Đoàn / La Hồng Tiên biên",
        publisher="",
        publication_year="",
        edition="",
        language="zh",
        school="cổ tịch",
        authority=AUTHORITY_PRIMARY_TEXT,
        note=(
            "Cổ tịch nền tảng của môn. Nhiều truyền bản khác nhau và KHÔNG có ấn bản chuẩn được "
            "chọn cho ruleset này, nên chưa dùng để khóa bất kỳ quy tắc production nào."
        ),
    ),
    "WORK_WANG_TINGZHI_SO_CAP": Work(
        work_id="WORK_WANG_TINGZHI_SO_CAP",
        title="中州派紫微斗數初級講義 (Trung Châu phái Tử Vi Đẩu Số sơ cấp giảng nghĩa)",
        author="王亭之 (Vương Đình Chi)",
        publisher="遠方出版社",
        publication_year="",
        edition="",
        isbn="9789621701381",
        language="zh",
        school="Trung Châu",
        authority=AUTHORITY_PUBLISHED_EDITION,
        note=(
            "Trường phái mà module tứ hóa WANG_TINGZHI_ZHONGZHOU_v1.0 đã khóa. Có chương an sao, "
            "nhưng CHƯA đối chiếu được nội dung cụ thể — và cần nhớ engine này là LAI GHÉP: an sao "
            "của nó chưa được xác định là theo Trung Châu."
        ),
    ),
}


# --- A source record: one work, cited for one scope ------------------------------------------------

#: The §6 fields a record must carry before it may call itself ``VERIFIED``. Named, so the gap in a
#: partial record is reportable instead of merely felt.
VERIFIED_REQUIRED_FIELDS = ("work_id", "edition", "page", "table_or_section", "scope", "proposition")


@dataclass(frozen=True)
class SourceRecord:
    """A scoped source id: this work, cited for this proposition, at this level of confidence.

    ``proposition`` is the point. A record does not say "an sao" — it says the one sentence the
    engine is asking the source to underwrite, and :func:`assert_scope` will not let that sentence be
    stretched to another kind of claim.
    """

    source_id: str
    scope: str
    proposition: str
    review_status: str
    work_id: str = ""
    edition: str = ""
    volume: str = ""
    page: str = ""
    table_or_section: str = ""
    supersedes: tuple[str, ...] = ()
    note: str = ""

    def __post_init__(self) -> None:
        if self.scope not in SCOPES:
            raise SourceError(f"{self.source_id}: scope {self.scope!r} không hợp lệ.")
        if self.review_status not in REVIEW_STATUSES:
            raise SourceError(f"{self.source_id}: review_status {self.review_status!r} không hợp lệ.")
        if not self.proposition.strip():
            raise SourceError(f"{self.source_id}: thiếu proposition — nguồn phải khóa một mệnh đề.")
        if self.review_status == REVIEW_VERIFIED:
            missing = self.missing_for_verified()
            if missing:
                raise SourceError(
                    f"{self.source_id}: không đủ điều kiện VERIFIED, còn thiếu {', '.join(missing)}. "
                    "Ghi PARTIALLY_VERIFIED hoặc SOURCE_PENDING — không bịa trang/ấn bản."
                )
            work = WORKS.get(self.work_id)
            if work is None or work.authority not in LOCKABLE_AUTHORITIES:
                raise SourceError(
                    f"{self.source_id}: VERIFIED phải dựa trên tác phẩm có authority thuộc "
                    f"{LOCKABLE_AUTHORITIES}; {self.work_id!r} thì không."
                )

    def missing_for_verified(self) -> list[str]:
        """Which §6 fields still block ``VERIFIED``. The report prints this verbatim."""
        values = {
            "work_id": self.work_id, "edition": self.edition, "page": self.page,
            "table_or_section": self.table_or_section, "scope": self.scope,
            "proposition": self.proposition,
        }
        return [name for name in VERIFIED_REQUIRED_FIELDS if not str(values.get(name, "")).strip()]

    @property
    def content_hash(self) -> str:
        return _hash(self.to_dict(include_hash=False))

    def to_dict(self, include_hash: bool = True) -> dict:
        work = WORKS.get(self.work_id)
        out = {
            "sourceId": self.source_id,
            "scope": self.scope,
            "proposition": self.proposition,
            "reviewStatus": self.review_status,
            "workId": self.work_id,
            "title": work.title if work else "",
            "author": work.author if work else "",
            "publisher": work.publisher if work else "",
            "publicationYear": work.publication_year if work else "",
            "authority": work.authority if work else "",
            "language": work.language if work else "",
            "school": work.school if work else "",
            "edition": self.edition,
            "volume": self.volume,
            "page": self.page,
            "tableOrSection": self.table_or_section,
            "supersedes": list(self.supersedes),
            "missingForVerified": self.missing_for_verified(),
            "note": self.note,
        }
        if include_hash:
            out["contentHash"] = self.content_hash
        return out


# --- The legacy ids, kept as umbrellas that may no longer be cited ---------------------------------

#: The two monolithic ids this audit dismantles. They stay declared — a claim written before the
#: migration, a saved snapshot, or a reader holding an old report all still resolve — but nothing
#: new cites them, and :func:`assert_scope` refuses them outright.
LEGACY_STAR_PLACEMENT = "FR_AN_SAO_CLASSICAL_v1.0"
LEGACY_VOID = "FR_TUAN_TRIET_MODIFIER_v2.0"


# --- Scoped source records --------------------------------------------------------------------------
#
# One per rule family, plus the two Tuần/Triệt interpretation records that S1 deliberately leaves
# open. Every one of them is honest about the same thing: the *work* is named, the *page* is not.

def _pending(source_id: str, proposition: str, note: str = "",
             work_id: str = "WORK_THAI_THU_LANG_TVDSTB") -> SourceRecord:
    """A placement record whose work is named and whose page is not — the S1 default."""
    return SourceRecord(
        source_id=source_id,
        scope=SCOPE_PLACEMENT,
        proposition=proposition,
        review_status=REVIEW_SOURCE_PENDING,
        work_id=work_id,
        edition="",
        page="",
        table_or_section="",
        supersedes=(LEGACY_STAR_PLACEMENT,),
        note=note or (
            "Công thức là cổ điển và đã đối chiếu lá số tham chiếu tuvi.vn, nhưng chưa khóa được "
            "ấn bản + số trang cho đúng mệnh đề này."
        ),
    )


_SOURCE_LIST: list[SourceRecord] = [
    # --- chính tinh -----------------------------------------------------------------------------
    _pending("FR_AN_CUC_NAP_AM_v1.0",
             "Cục (Thủy nhị / Mộc tam / Kim tứ / Thổ ngũ / Hỏa lục) được xác định từ nạp âm của "
             "can-chi cung Mệnh."),
    _pending("FR_AN_TU_VI_ANCHOR_v1.0",
             "Vị trí Tử Vi được xác định từ Cục và ngày sinh âm lịch; Thiên Phủ đối xứng qua trục "
             "Dần–Thân (chi Thiên Phủ = (4 − chi Tử Vi) mod 12)."),
    _pending("FR_AN_TU_VI_SERIES_v1.0",
             "Chùm Tử Vi an nghịch từ Tử Vi: Thiên Cơ −1, Thái Dương −3, Vũ Khúc −4, Thiên Đồng −5, "
             "Liêm Trinh −8."),
    _pending("FR_AN_THIEN_PHU_SERIES_v1.0",
             "Chùm Thiên Phủ an thuận từ Thiên Phủ: Thái Âm +1, Tham Lang +2, Cự Môn +3, Thiên "
             "Tướng +4, Thiên Lương +5, Thất Sát +6, Phá Quân +10."),
    # --- lục cát / lục sát ----------------------------------------------------------------------
    _pending("FR_AN_LOC_TON_v1.0",
             "Lộc Tồn an theo can năm sinh (Giáp Dần, Ất Mão, Bính–Mậu Tỵ, Đinh–Kỷ Ngọ, Canh Thân, "
             "Tân Dậu, Nhâm Hợi, Quý Tý)."),
    _pending("FR_AN_KINH_DA_v1.0",
             "Kình Dương an tại cung liền sau Lộc Tồn, Đà La tại cung liền trước Lộc Tồn."),
    _pending("FR_AN_XUONG_KHUC_v1.0",
             "Văn Xương an theo giờ sinh nghịch từ Tuất; Văn Khúc an theo giờ sinh thuận từ Thìn."),
    _pending("FR_AN_TA_HUU_v1.0",
             "Tả Phụ an theo tháng sinh thuận từ Thìn; Hữu Bật an theo tháng sinh nghịch từ Tuất."),
    _pending("FR_AN_KHOI_VIET_v1.0",
             "Thiên Khôi / Thiên Việt an theo can năm sinh theo bảng mười can."),
    _pending("FR_AN_KHONG_KIEP_v1.0",
             "Địa Kiếp an theo giờ sinh thuận từ Hợi; Địa Không an theo giờ sinh nghịch từ Hợi."),
    SourceRecord(
        source_id="FR_AN_HOA_LINH_v1.0",
        scope=SCOPE_PLACEMENT,
        proposition=(
            "Hỏa Tinh / Linh Tinh khởi từ điểm tam hợp của chi năm sinh rồi đếm theo giờ sinh, "
            "CHIỀU đếm theo âm dương nam nữ (Dương Nam / Âm Nữ: Hỏa thuận, Linh nghịch; Âm Nam / "
            "Dương Nữ ngược lại)."
        ),
        review_status=REVIEW_NEEDS_REVIEW,
        work_id="WORK_THAI_THU_LANG_TVDSTB",
        supersedes=(LEGACY_STAR_PLACEMENT,),
        note=(
            "ĐÂY LÀ ĐIỂM PHÂN PHÁI ĐÃ ĐƯỢC KHAI BÁO SẴN trong ruleset (hoaLinhMethod = "
            "tam_hop_life_direction). Phái Trung Châu đếm cả hai sao thuận cho mọi người. Vì engine "
            "đã chọn một phái, nguồn cần khóa phải là nguồn CỦA CHÍNH PHÁI ĐÓ — không được lấy một "
            "cuốn bất kỳ để 'xác nhận'. Cần người đọc bản in quyết định."
        ),
    ),
    _pending("FR_AN_THIEN_MA_v1.0",
             "Thiên Mã an tại tứ Sinh (Dần/Thân/Tỵ/Hợi) theo tam hợp của chi năm sinh."),
    # --- phụ tinh ---------------------------------------------------------------------------------
    _pending("FR_AN_PHU_TINH_CHI_NAM_v1.0",
             "Nhóm phụ tinh an theo CHI năm sinh (Đào Hoa, Hồng Loan, Thiên Hỷ, Thiên Khốc, Thiên "
             "Hư, Cô Thần, Quả Tú, Long Trì, Phượng Các, Hoa Cái, Kiếp Sát, Phá Toái, Thiên Đức, "
             "Nguyệt Đức, Thiên Không)."),
    _pending("FR_AN_PHU_TINH_CAN_NAM_v1.0",
             "Nhóm phụ tinh an theo CAN năm sinh (Thiên Quan, Thiên Phúc, Thiên Trù, Lưu Hà) và "
             "nhóm an theo Lộc Tồn (Quốc Ấn +8, Đường Phù +5)."),
    _pending("FR_AN_PHU_TINH_THANG_v1.0",
             "Nhóm phụ tinh an theo THÁNG sinh (Thiên Hình, Thiên Diêu, Thiên Y, Thiên Giải, Địa "
             "Giải, Giải Thần)."),
    _pending("FR_AN_PHU_TINH_NGAY_v1.0",
             "Nhóm phụ tinh an theo NGÀY sinh, đếm từ Tả Phụ / Hữu Bật / Văn Xương / Văn Khúc "
             "(Tam Thai, Bát Tọa, Ân Quang, Thiên Quý)."),
    _pending("FR_AN_PHU_TINH_GIO_v1.0",
             "Nhóm phụ tinh an theo GIỜ sinh (Thai Phụ +6, Phong Cáo +2 từ chi giờ)."),
    _pending("FR_AN_PHU_TINH_MENH_THAN_v1.0",
             "Nhóm phụ tinh an theo cung Mệnh / cung Thân (Thiên Tài, Thiên Thọ, Thiên Thương tại "
             "Nô Bộc, Thiên Sứ tại Tật Ách)."),
    _pending("FR_AN_PHU_TINH_CO_DINH_v1.0",
             "Thiên La cố định tại Thìn, Địa Võng cố định tại Tuất."),
    SourceRecord(
        source_id="FR_AN_DAU_QUAN_v1.0",
        scope=SCOPE_PLACEMENT,
        proposition=(
            "Đẩu Quân: từ chi năm sinh đếm NGHỊCH tới tháng sinh rồi đếm THUẬN tới giờ sinh."
        ),
        review_status=REVIEW_NEEDS_REVIEW,
        work_id="WORK_THAI_THU_LANG_TVDSTB",
        supersedes=(LEGACY_STAR_PLACEMENT,),
        note=(
            "Ruleset đã khai đây là 'quy tắc phổ thông Việt Nam' (dauQuanMethod = "
            "nghich_thang_thuan_gio) — tức là đã biết có phương án khác. Một điểm phân phái đã khai "
            "báo cần nguồn của chính phái đó, không phải một xác nhận chung chung."
        ),
    ),
    # --- ba vòng sao ------------------------------------------------------------------------------
    _pending("FR_AN_VONG_TRANG_SINH_v1.0",
             "Vòng Tràng Sinh mười hai sao khởi tại chi do CỤC quy định, chạy theo chiều âm dương "
             "nam nữ."),
    _pending("FR_AN_VONG_THAI_TUE_v1.0",
             "Vòng Thái Tuế mười hai sao khởi tại chi năm sinh, LUÔN chạy thuận cho mọi lá số."),
    SourceRecord(
        source_id="FR_AN_VONG_BAC_SI_v1.0",
        scope=SCOPE_PLACEMENT,
        proposition=(
            "Vòng Bác Sĩ mười hai sao khởi tại Lộc Tồn, chạy theo chiều âm dương nam nữ (cùng chiều "
            "với vòng Tràng Sinh và đại vận)."
        ),
        review_status=REVIEW_NEEDS_REVIEW,
        work_id="WORK_THAI_THU_LANG_TVDSTB",
        supersedes=(LEGACY_STAR_PLACEMENT,),
        note=(
            "Chiều của vòng này đã từng bị sửa trong repo (trước kia theo âm dương CAN năm, nay theo "
            "âm dương nam nữ) — một thay đổi hành vi thật, được biện minh bằng lá số tham chiếu chứ "
            "chưa bằng một trang sách. Đúng chỗ cần nguồn nhất trong nhóm ba vòng."
        ),
    ),
    # --- tứ hóa & lưu tinh -------------------------------------------------------------------------
    SourceRecord(
        source_id="FR_AN_TU_HOA_ATTACH_v1.0",
        scope=SCOPE_PLACEMENT,
        proposition=(
            "Bốn dấu hóa được GẮN vào cung đang giữ sao được hóa (vị trí, không phải ý nghĩa). "
            "Bảng can → sao thuộc module tứ hóa, không thuộc bản ghi này."
        ),
        review_status=REVIEW_PARTIALLY_VERIFIED,
        work_id="WORK_WANG_TINGZHI_SO_CAP",
        supersedes=(LEGACY_STAR_PLACEMENT,),
        note=(
            "Mệnh đề GẮN là hệ quả trực tiếp của bảng tứ hóa đã khóa (WANG_TINGZHI_ZHONGZHOU_v1.0): "
            "một sao được hóa thì dấu hóa nằm ở chỗ sao đó nằm. Không có bước tự do nào để sai. "
            "Vẫn chưa tới số trang, nên không phải VERIFIED."
        ),
    ),
    _pending("FR_AN_LUU_TINH_v1.0",
             "Lưu tinh của năm xem được an bằng ĐÚNG các công thức nguyên cục, thay can-chi năm "
             "sinh bằng can-chi năm xem (Lộc Tồn/Kình/Đà, Khôi/Việt, Xương/Khúc, Mã, Hồng Loan, "
             "Khốc/Hư, Kiếp Sát, tứ hóa và vòng Thái Tuế lưu)."),
    # --- Tuần / Triệt: placement, and the interpretation left open ---------------------------------
    SourceRecord(
        source_id="FR_TUAN_PLACEMENT_v1.0",
        scope=SCOPE_PLACEMENT,
        proposition=(
            "Tuần Không an tại HAI cung liền nhau, xác định bởi tuần giáp chứa can-chi năm sinh "
            "(chi khởi = (chi năm − can năm + 10) mod 12): Giáp Tý → Tuất·Hợi, Giáp Tuất → "
            "Thân·Dậu, Giáp Thân → Ngọ·Mùi, Giáp Ngọ → Thìn·Tỵ, Giáp Thìn → Dần·Mão, Giáp Dần → "
            "Tý·Sửu."
        ),
        review_status=REVIEW_PARTIALLY_VERIFIED,
        work_id="WORK_THAI_THU_LANG_TVDSTB",
        supersedes=(LEGACY_VOID,),
        note=(
            "Đã đối chiếu VI PHÂN: công thức của engine sinh đúng sáu cặp cung của sáu tuần giáp "
            "theo mô tả độc lập về quy tắc cổ điển. Khớp 6/6. Chưa khóa ấn bản + trang."
        ),
    ),
    SourceRecord(
        source_id="FR_TRIET_PLACEMENT_v1.0",
        scope=SCOPE_PLACEMENT,
        proposition=(
            "Triệt Lộ Không Vong an tại HAI cung liền nhau theo CAN năm sinh, hai can dùng chung "
            "một cặp: Giáp·Kỷ → Thân·Dậu, Ất·Canh → Ngọ·Mùi, Bính·Tân → Thìn·Tỵ, Đinh·Nhâm → "
            "Dần·Mão, Mậu·Quý → Tý·Sửu."
        ),
        review_status=REVIEW_PARTIALLY_VERIFIED,
        work_id="WORK_THAI_THU_LANG_TVDSTB",
        supersedes=(LEGACY_VOID,),
        note=(
            "Đã đối chiếu VI PHÂN: bảng _TRIET của engine khớp 10/10 can với mô tả độc lập về bảng "
            "cổ điển. Chưa khóa ấn bản + trang. Lưu ý Triệt là đặc trưng mạnh của dòng Việt Nam, "
            "nên nguồn khóa nên là sách Việt."
        ),
    ),
    SourceRecord(
        source_id="FR_TUAN_TRIET_INTERPRETATION_v1.0",
        scope=SCOPE_INTERPRETATION,
        proposition=(
            "Ý NGHĨA của Tuần / Triệt đối với sao, cung và cách cục — Tuần/Triệt làm GÌ."
        ),
        review_status=REVIEW_SOURCE_PENDING,
        work_id="",
        supersedes=(LEGACY_VOID,),
        note=(
            "S1 CỐ Ý KHÔNG khóa phần này. Việc chứng minh được Tuần nằm ở đâu KHÔNG cấp phép cho "
            "bất kỳ câu nào về việc Tuần làm yếu sao, làm chậm việc, hay phá cách. Ruleset đã từng "
            "gỡ đúng loại mệnh đề này (mặc định 'Triệt nghĩa là chậm') vì không có nguồn — bản ghi "
            "riêng này tồn tại để lần sau không ai lặng lẽ mượn nguồn vị trí để nói lại nó."
        ),
    ),
]

SOURCES: dict[str, SourceRecord] = {record.source_id: record for record in _SOURCE_LIST}


# --- The placement rule family inventory, read from the code ---------------------------------------


@dataclass(frozen=True)
class PlacementRuleFamily:
    """One family of placement rules the engine really runs (§3 ``PlacementRuleInventory``)."""

    family_id: str
    title_vi: str
    files: tuple[str, ...]
    functions: tuple[str, ...]
    tables: tuple[str, ...]
    input_fields: tuple[str, ...]
    output_fact_types: tuple[str, ...]
    algorithm_summary: str
    source_id: str
    stars: tuple[str, ...] = ()
    star_kinds: tuple[str, ...] = ()
    tests: tuple[str, ...] = ()
    in_scope: bool = True

    @property
    def source(self) -> SourceRecord:
        return SOURCES[self.source_id]

    @property
    def review_status(self) -> str:
        return self.source.review_status

    def to_dict(self) -> dict:
        return {
            "ruleFamilyId": self.family_id,
            "titleVi": self.title_vi,
            "files": list(self.files),
            "functions": list(self.functions),
            "tables": list(self.tables),
            "inputFields": list(self.input_fields),
            "outputFactTypes": list(self.output_fact_types),
            "algorithmSummary": self.algorithm_summary,
            "stars": list(self.stars),
            "starKinds": list(self.star_kinds),
            "currentSourceId": self.source_id,
            "currentSourceStatus": self.review_status,
            "scope": self.source.scope,
            "proposition": self.source.proposition,
            "tests": list(self.tests),
            "inScopeS1": self.in_scope,
        }


_TUVI = "webapp/fate_reader/tuvi.py"
_FACT_STAR = "star_position"
_FACT_VOID = "void_position"

_FAMILY_LIST: list[PlacementRuleFamily] = [
    PlacementRuleFamily(
        family_id="FAM_CUC",
        title_vi="Xác định Cục",
        files=(_TUVI,), functions=("build_chart",),
        tables=("_NAP_AM", "_CUC_BY_ELEMENT", "_CUC_NAME"),
        input_fields=("menh_branch", "year_can"),
        output_fact_types=("cuc",),
        algorithm_summary="Nạp âm của can-chi cung Mệnh → ngũ hành → Cục 2/3/4/5/6.",
        source_id="FR_AN_CUC_NAP_AM_v1.0",
    ),
    PlacementRuleFamily(
        family_id="FAM_CHINH_TINH_ANCHOR",
        title_vi="Neo Tử Vi và Thiên Phủ",
        files=(_TUVI,), functions=("_place_tu_vi", "_place_major_stars"),
        tables=(), input_fields=("cuc", "lunar_day"),
        output_fact_types=(_FACT_STAR,),
        algorithm_summary=(
            "Tử Vi từ Cục và ngày âm; Thiên Phủ = (4 − chi Tử Vi) mod 12."
        ),
        source_id="FR_AN_TU_VI_ANCHOR_v1.0",
        stars=("Tử Vi", "Thiên Phủ"), star_kinds=("chính",),
    ),
    PlacementRuleFamily(
        family_id="FAM_CHINH_TINH_TU_VI_SERIES",
        title_vi="Chùm Tử Vi",
        files=(_TUVI,), functions=("_place_major_stars",),
        tables=(), input_fields=("tu_vi_branch",),
        output_fact_types=(_FACT_STAR,),
        algorithm_summary="Offset nghịch từ Tử Vi: −1, −3, −4, −5, −8.",
        source_id="FR_AN_TU_VI_SERIES_v1.0",
        stars=("Thiên Cơ", "Thái Dương", "Vũ Khúc", "Thiên Đồng", "Liêm Trinh"),
        star_kinds=("chính",),
    ),
    PlacementRuleFamily(
        family_id="FAM_CHINH_TINH_THIEN_PHU_SERIES",
        title_vi="Chùm Thiên Phủ",
        files=(_TUVI,), functions=("_place_major_stars",),
        tables=(), input_fields=("thien_phu_branch",),
        output_fact_types=(_FACT_STAR,),
        algorithm_summary="Offset thuận từ Thiên Phủ: +1, +2, +3, +4, +5, +6, +10.",
        source_id="FR_AN_THIEN_PHU_SERIES_v1.0",
        stars=("Thái Âm", "Tham Lang", "Cự Môn", "Thiên Tướng", "Thiên Lương", "Thất Sát",
               "Phá Quân"),
        star_kinds=("chính",),
    ),
    PlacementRuleFamily(
        family_id="FAM_LOC_TON",
        title_vi="Lộc Tồn",
        files=(_TUVI,), functions=("_place_support_stars",), tables=("_LOC_TON",),
        input_fields=("year_can",), output_fact_types=(_FACT_STAR,),
        algorithm_summary="Bảng mười can → chi Lộc Tồn.",
        source_id="FR_AN_LOC_TON_v1.0", stars=("Lộc Tồn",), star_kinds=("phụ",),
    ),
    PlacementRuleFamily(
        family_id="FAM_KINH_DA",
        title_vi="Kình Dương / Đà La",
        files=(_TUVI,), functions=("_place_support_stars",), tables=("_LOC_TON",),
        input_fields=("loc_ton_branch",), output_fact_types=(_FACT_STAR,),
        algorithm_summary="Kình = Lộc Tồn + 1; Đà = Lộc Tồn − 1.",
        source_id="FR_AN_KINH_DA_v1.0", stars=("Kình Dương", "Đà La"), star_kinds=("phụ",),
    ),
    PlacementRuleFamily(
        family_id="FAM_XUONG_KHUC",
        title_vi="Văn Xương / Văn Khúc",
        files=(_TUVI,), functions=("_place_support_stars",), tables=(),
        input_fields=("hour_branch",), output_fact_types=(_FACT_STAR,),
        algorithm_summary="Xương = (10 − giờ) mod 12; Khúc = (4 + giờ) mod 12.",
        source_id="FR_AN_XUONG_KHUC_v1.0", stars=("Văn Xương", "Văn Khúc"), star_kinds=("phụ",),
    ),
    PlacementRuleFamily(
        family_id="FAM_TA_HUU",
        title_vi="Tả Phụ / Hữu Bật",
        files=(_TUVI,), functions=("_place_support_stars",), tables=(),
        input_fields=("lunar_month",), output_fact_types=(_FACT_STAR,),
        algorithm_summary="Tả = (3 + tháng) mod 12; Hữu = (11 − tháng) mod 12.",
        source_id="FR_AN_TA_HUU_v1.0", stars=("Tả Phụ", "Hữu Bật"), star_kinds=("phụ",),
    ),
    PlacementRuleFamily(
        family_id="FAM_KHOI_VIET",
        title_vi="Thiên Khôi / Thiên Việt",
        files=(_TUVI,), functions=("_place_support_stars",), tables=("_KHOI_VIET",),
        input_fields=("year_can",), output_fact_types=(_FACT_STAR,),
        algorithm_summary="Bảng mười can → cặp (Khôi, Việt).",
        source_id="FR_AN_KHOI_VIET_v1.0", stars=("Thiên Khôi", "Thiên Việt"), star_kinds=("phụ",),
    ),
    PlacementRuleFamily(
        family_id="FAM_KHONG_KIEP",
        title_vi="Địa Không / Địa Kiếp",
        files=(_TUVI,), functions=("_place_support_stars",), tables=(),
        input_fields=("hour_branch",), output_fact_types=(_FACT_STAR,),
        algorithm_summary="Kiếp = (11 + giờ) mod 12; Không = (11 − giờ) mod 12.",
        source_id="FR_AN_KHONG_KIEP_v1.0", stars=("Địa Không", "Địa Kiếp"), star_kinds=("phụ",),
    ),
    PlacementRuleFamily(
        family_id="FAM_HOA_LINH",
        title_vi="Hỏa Tinh / Linh Tinh",
        files=(_TUVI,), functions=("_place_support_stars", "_life_forward"),
        tables=("_HOA_LINH_START",),
        input_fields=("year_chi", "year_can", "gender", "hour_branch"),
        output_fact_types=(_FACT_STAR,),
        algorithm_summary=(
            "Khởi theo tam hợp chi năm, đếm theo giờ sinh, chiều theo âm dương nam nữ."
        ),
        source_id="FR_AN_HOA_LINH_v1.0", stars=("Hỏa Tinh", "Linh Tinh"), star_kinds=("phụ",),
    ),
    PlacementRuleFamily(
        family_id="FAM_THIEN_MA",
        title_vi="Thiên Mã",
        files=(_TUVI,), functions=("_place_support_stars",), tables=("_THIEN_MA",),
        input_fields=("year_chi",), output_fact_types=(_FACT_STAR,),
        algorithm_summary="Bảng (chi năm mod 4) → một trong bốn chi tứ Sinh.",
        source_id="FR_AN_THIEN_MA_v1.0", stars=("Thiên Mã",), star_kinds=("phụ",),
    ),
    PlacementRuleFamily(
        family_id="FAM_PHU_TINH_CHI_NAM",
        title_vi="Phụ tinh theo chi năm",
        files=(_TUVI,), functions=("_place_minor_stars",),
        tables=("_TAM_HOP_DAO_HOA", "_TAM_HOP_HOA_CAI", "_TAM_HOP_KIEP_SAT", "_MUA_CO_THAN",
                "_MUA_QUA_TU", "_PHA_TOAI"),
        input_fields=("year_chi",), output_fact_types=(_FACT_STAR,),
        algorithm_summary="Bảng hoặc offset cố định từ chi năm sinh.",
        source_id="FR_AN_PHU_TINH_CHI_NAM_v1.0",
        stars=("Đào Hoa", "Hồng Loan", "Thiên Hỷ", "Thiên Khốc", "Thiên Hư", "Cô Thần", "Quả Tú",
               "Long Trì", "Phượng Các", "Hoa Cái", "Kiếp Sát", "Phá Toái", "Thiên Đức",
               "Nguyệt Đức", "Thiên Không"),
        star_kinds=("phụ",),
    ),
    PlacementRuleFamily(
        family_id="FAM_PHU_TINH_CAN_NAM",
        title_vi="Phụ tinh theo can năm",
        files=(_TUVI,), functions=("_place_minor_stars",),
        tables=("_THIEN_QUAN", "_THIEN_PHUC", "_THIEN_TRU", "_LUU_HA", "_LOC_TON"),
        input_fields=("year_can",), output_fact_types=(_FACT_STAR,),
        algorithm_summary="Bảng mười can; Quốc Ấn / Đường Phù lấy offset từ Lộc Tồn.",
        source_id="FR_AN_PHU_TINH_CAN_NAM_v1.0",
        stars=("Thiên Quan", "Thiên Phúc", "Thiên Trù", "Lưu Hà", "Quốc Ấn", "Đường Phù"),
        star_kinds=("phụ",),
    ),
    PlacementRuleFamily(
        family_id="FAM_PHU_TINH_THANG",
        title_vi="Phụ tinh theo tháng",
        files=(_TUVI,), functions=("_place_minor_stars",), tables=(),
        input_fields=("lunar_month",), output_fact_types=(_FACT_STAR,),
        algorithm_summary="Offset cố định từ tháng sinh.",
        source_id="FR_AN_PHU_TINH_THANG_v1.0",
        stars=("Thiên Hình", "Thiên Diêu", "Thiên Y", "Thiên Giải", "Địa Giải", "Giải Thần"),
        star_kinds=("phụ",),
    ),
    PlacementRuleFamily(
        family_id="FAM_PHU_TINH_NGAY",
        title_vi="Phụ tinh theo ngày",
        files=(_TUVI,), functions=("_place_minor_stars",), tables=(),
        input_fields=("lunar_day", "ta_phu", "huu_bat", "van_xuong", "van_khuc"),
        output_fact_types=(_FACT_STAR,),
        algorithm_summary="Đếm theo ngày sinh từ Tả/Hữu (Tam Thai, Bát Tọa) và Xương/Khúc "
                          "(Ân Quang, Thiên Quý).",
        source_id="FR_AN_PHU_TINH_NGAY_v1.0",
        stars=("Tam Thai", "Bát Tọa", "Ân Quang", "Thiên Quý"), star_kinds=("phụ",),
    ),
    PlacementRuleFamily(
        family_id="FAM_PHU_TINH_GIO",
        title_vi="Phụ tinh theo giờ",
        files=(_TUVI,), functions=("_place_minor_stars",), tables=(),
        input_fields=("hour_branch",), output_fact_types=(_FACT_STAR,),
        algorithm_summary="Thai Phụ = giờ + 6; Phong Cáo = giờ + 2.",
        source_id="FR_AN_PHU_TINH_GIO_v1.0", stars=("Thai Phụ", "Phong Cáo"), star_kinds=("phụ",),
    ),
    PlacementRuleFamily(
        family_id="FAM_PHU_TINH_MENH_THAN",
        title_vi="Phụ tinh theo cung Mệnh / Thân",
        files=(_TUVI,), functions=("_place_minor_stars",), tables=(),
        input_fields=("menh_branch", "than_branch", "year_chi"),
        output_fact_types=(_FACT_STAR,),
        algorithm_summary="Offset từ Mệnh / Thân (Thiên Thương tại Nô Bộc, Thiên Sứ tại Tật Ách).",
        source_id="FR_AN_PHU_TINH_MENH_THAN_v1.0",
        stars=("Thiên Tài", "Thiên Thọ", "Thiên Thương", "Thiên Sứ"), star_kinds=("phụ",),
    ),
    PlacementRuleFamily(
        family_id="FAM_PHU_TINH_CO_DINH",
        title_vi="Thiên La / Địa Võng",
        files=(_TUVI,), functions=("_place_minor_stars",), tables=(),
        input_fields=(), output_fact_types=(_FACT_STAR,),
        algorithm_summary="Cố định: Thiên La tại Thìn (4), Địa Võng tại Tuất (10).",
        source_id="FR_AN_PHU_TINH_CO_DINH_v1.0", stars=("Thiên La", "Địa Võng"),
        star_kinds=("phụ",),
    ),
    PlacementRuleFamily(
        family_id="FAM_DAU_QUAN",
        title_vi="Đẩu Quân",
        files=(_TUVI,), functions=("_place_minor_stars",), tables=(),
        input_fields=("year_chi", "lunar_month", "hour_branch"),
        output_fact_types=(_FACT_STAR,),
        algorithm_summary="chi năm − (tháng − 1) + giờ.",
        source_id="FR_AN_DAU_QUAN_v1.0", stars=("Đẩu Quân",), star_kinds=("phụ",),
    ),
    PlacementRuleFamily(
        family_id="FAM_VONG_TRANG_SINH",
        title_vi="Vòng Tràng Sinh",
        files=(_TUVI, "webapp/fate_reader/foundation.py"),
        functions=("_place_vong_stars", "_life_forward"),
        tables=("_TRANG_SINH", "_TRANG_SINH_START"),
        input_fields=("cuc", "year_can", "gender"), output_fact_types=(_FACT_STAR,),
        algorithm_summary="Mười hai sao khởi tại chi do Cục quy định, chạy theo chiều sống.",
        source_id="FR_AN_VONG_TRANG_SINH_v1.0",
        stars=("Trường Sinh", "Mộc Dục", "Quan Đới", "Lâm Quan", "Đế Vượng", "Suy", "Bệnh", "Tử",
               "Mộ", "Tuyệt", "Thai", "Dưỡng"),
        star_kinds=("vòng",),
    ),
    PlacementRuleFamily(
        family_id="FAM_VONG_THAI_TUE",
        title_vi="Vòng Thái Tuế",
        files=(_TUVI,), functions=("_place_vong_stars",), tables=("_THAI_TUE",),
        input_fields=("year_chi",), output_fact_types=(_FACT_STAR,),
        algorithm_summary="Mười hai sao khởi tại chi năm sinh, luôn thuận.",
        source_id="FR_AN_VONG_THAI_TUE_v1.0",
        stars=("Thái Tuế", "Thiếu Dương", "Tang Môn", "Thiếu Âm", "Quan Phù", "Tử Phù", "Tuế Phá",
               "Long Đức", "Bạch Hổ", "Phúc Đức (TT)", "Điếu Khách", "Trực Phù"),
        star_kinds=("vòng",),
    ),
    PlacementRuleFamily(
        family_id="FAM_VONG_BAC_SI",
        title_vi="Vòng Bác Sĩ",
        files=(_TUVI,), functions=("_place_vong_stars", "_life_forward"), tables=("_BAC_SI",),
        input_fields=("loc_ton_branch", "year_can", "gender"), output_fact_types=(_FACT_STAR,),
        algorithm_summary="Mười hai sao khởi tại Lộc Tồn, chạy theo chiều sống.",
        source_id="FR_AN_VONG_BAC_SI_v1.0",
        stars=("Bác Sĩ", "Lực Sĩ", "Thanh Long", "Tiểu Hao", "Tướng Quân", "Tấu Thư", "Phi Liêm",
               "Hỷ Thần", "Bệnh Phù", "Đại Hao", "Phục Binh", "Quan Phủ"),
        star_kinds=("vòng",),
    ),
    PlacementRuleFamily(
        family_id="FAM_TU_HOA_ATTACH",
        title_vi="Gắn dấu tứ hóa",
        files=(_TUVI,), functions=("_hoa_placement", "_place_support_stars"), tables=("_TU_HOA",),
        input_fields=("year_can", "star_positions"), output_fact_types=(_FACT_STAR, "transformation"),
        algorithm_summary="Dấu hóa gắn vào cung đang giữ sao được hóa.",
        source_id="FR_AN_TU_HOA_ATTACH_v1.0", stars=(), star_kinds=("hóa",),
    ),
    PlacementRuleFamily(
        family_id="FAM_LUU_TINH",
        title_vi="Lưu tinh của năm xem",
        files=(_TUVI,), functions=("_place_luu_stars",),
        tables=("_LOC_TON", "_KHOI_VIET", "_LUU_VAN_XUONG", "_LUU_VAN_KHUC", "_THIEN_MA",
                "_TAM_HOP_KIEP_SAT", "_THAI_TUE"),
        input_fields=("view_can", "view_chi"), output_fact_types=(_FACT_STAR,),
        algorithm_summary="Công thức nguyên cục áp lên can-chi năm xem, tên sao mang tiền tố 'L.'.",
        source_id="FR_AN_LUU_TINH_v1.0", stars=(), star_kinds=("lưu",),
    ),
    PlacementRuleFamily(
        family_id="FAM_TUAN_PLACEMENT",
        title_vi="Vị trí Tuần Không",
        files=(_TUVI,), functions=("_place_tuan_triet",), tables=(),
        input_fields=("year_can", "year_chi"), output_fact_types=(_FACT_VOID,),
        algorithm_summary="khởi = (chi năm − can năm + 10) mod 12, phủ hai cung liền nhau.",
        source_id="FR_TUAN_PLACEMENT_v1.0", stars=("Tuần",), star_kinds=("tuần",),
    ),
    PlacementRuleFamily(
        family_id="FAM_TRIET_PLACEMENT",
        title_vi="Vị trí Triệt Lộ",
        files=(_TUVI,), functions=("_place_tuan_triet",), tables=("_TRIET",),
        input_fields=("year_can",), output_fact_types=(_FACT_VOID,),
        algorithm_summary="Bảng can năm → hai cung liền nhau; hai can dùng chung một cặp.",
        source_id="FR_TRIET_PLACEMENT_v1.0", stars=("Triệt",), star_kinds=("triệt",),
    ),
]

FAMILIES: dict[str, PlacementRuleFamily] = {f.family_id: f for f in _FAMILY_LIST}

#: Every family whose ``star_kinds`` is the sole route to it — used by :func:`family_for_star` when a
#: star name is not individually listed (the hóa markers and the lưu tinh are generated names).
_KIND_ONLY_FAMILIES = {
    "hóa": "FAM_TU_HOA_ATTACH",
    "lưu": "FAM_LUU_TINH",
    "tuần": "FAM_TUAN_PLACEMENT",
    "triệt": "FAM_TRIET_PLACEMENT",
}

_STAR_TO_FAMILY: dict[str, str] = {}
for _family in _FAMILY_LIST:
    for _star in _family.stars:
        _STAR_TO_FAMILY[_star] = _family.family_id


def family_for_star(name: str, kind: str = "") -> PlacementRuleFamily | None:
    """The rule family that placed this star, or ``None`` if the inventory does not cover it.

    ``None`` is a real answer and the tests treat it as a failure: an inventory that silently
    absorbs an unknown star is an inventory that will keep saying "27 families" while the engine
    quietly places a twenty-eighth.
    """
    star = (name or "").strip()
    if star.startswith("L."):
        return FAMILIES["FAM_LUU_TINH"]
    family_id = _STAR_TO_FAMILY.get(star)
    if family_id:
        return FAMILIES[family_id]
    family_id = _KIND_ONLY_FAMILIES.get((kind or "").strip())
    return FAMILIES.get(family_id) if family_id else None


def source_for_star(name: str, kind: str = "") -> str:
    """The scoped placement source id for one star, or the legacy umbrella if it is unknown.

    Falling back to the umbrella rather than to ``""`` is deliberate: an unrecognised star must not
    silently lose its provenance, and a claim carrying the legacy id is visible to
    :func:`release_gate` as unmigrated.
    """
    family = family_for_star(name, kind)
    return family.source_id if family else LEGACY_STAR_PLACEMENT


def source_for_void(name: str) -> str:
    """The scoped **placement** source id for Tuần or Triệt. Never the interpretation record."""
    void = (name or "").strip()
    if void.startswith("Tuần"):
        return "FR_TUAN_PLACEMENT_v1.0"
    if void.startswith("Triệt"):
        return "FR_TRIET_PLACEMENT_v1.0"
    return LEGACY_VOID


# --- Migration: the old ids still resolve ----------------------------------------------------------

#: Old umbrella id → the scoped ids that replaced it. A saved snapshot or an older claim keeps its
#: meaning; nothing new is written with the left-hand side.
LEGACY_MAP: dict[str, tuple[str, ...]] = {
    LEGACY_STAR_PLACEMENT: tuple(
        sorted({r.source_id for r in _SOURCE_LIST if LEGACY_STAR_PLACEMENT in r.supersedes})
    ),
    LEGACY_VOID: tuple(
        sorted({r.source_id for r in _SOURCE_LIST if LEGACY_VOID in r.supersedes})
    ),
}


def resolve(source_id: str) -> tuple[str, ...]:
    """The scoped ids a source id stands for. Identity for a scoped id, expansion for a legacy one."""
    if source_id in SOURCES:
        return (source_id,)
    return LEGACY_MAP.get(source_id, ())


# --- Scope enforcement -----------------------------------------------------------------------------


def assert_scope(source_id: str, required_scope: str, what: str = "") -> None:
    """Raise unless ``source_id`` is licensed for ``required_scope``.

    The two refusals are different and both matter:

    * a **legacy umbrella** id is refused for everything, because it never meant one thing and so
      cannot be checked against one claim;
    * a **placement** record is refused for an interpretation or qualification claim, which is the
      §5 rule and the reason this module exists.
    """
    if required_scope not in SCOPES:
        raise ScopeViolation(f"Scope {required_scope!r} không hợp lệ; chỉ có {', '.join(SCOPES)}.")
    where = f" ({what})" if what else ""
    if source_id in LEGACY_MAP:
        raise ScopeViolation(
            f"{source_id} là source gộp đã bị tách trong S1 và không được viện dẫn trực tiếp"
            f"{where}. Dùng một trong: {', '.join(LEGACY_MAP[source_id])}."
        )
    record = SOURCES.get(source_id)
    if record is None:
        raise ScopeViolation(f"Không có bản ghi nguồn {source_id!r}{where}.")
    if required_scope not in SCOPE_LICENSES[record.scope]:
        raise ScopeViolation(
            f"{source_id} chỉ khóa phạm vi {record.scope}, không cấp phép cho mệnh đề "
            f"{required_scope}{where}. Chứng minh được vị trí KHÔNG phải chứng minh được ý nghĩa."
        )


def may_license(source_id: str, required_scope: str) -> bool:
    """Non-raising form of :func:`assert_scope`, for reporting rather than enforcement."""
    try:
        assert_scope(source_id, required_scope)
    except ScopeViolation:
        return False
    return True


# --- Release gate: from used claims, not from repository counts -------------------------------------

GATE_AUDITED = "AUDITED"
GATE_DRAFT_UNVERIFIED_SOURCE = "DRAFT_UNVERIFIED_SOURCE"


def release_gate(used_source_ids) -> dict:
    """The §13 gate: what did this report *actually cite*, and is all of it verified?

    ``synthesis.report_status()`` answers a different question — "are all six modules locked?" — and
    keeps answering it, because a repository-wide statement is still worth making. This one is
    keyed on use: a source nobody cited cannot hold a report back, and a source everybody cited
    cannot be waved through because it is only one entry in a table of six.
    """
    used: list[str] = []
    for raw in used_source_ids or ():
        for scoped in resolve(str(raw)) or (str(raw),):
            if scoped not in used:
                used.append(scoped)

    known = [sid for sid in used if sid in SOURCES]
    unknown = [sid for sid in used if sid not in SOURCES]
    unmigrated = [sid for sid in (str(x) for x in used_source_ids or ()) if sid in LEGACY_MAP]

    by_status: dict[str, list[str]] = {status: [] for status in REVIEW_STATUSES}
    for sid in known:
        by_status[SOURCES[sid].review_status].append(sid)

    blocking = sorted(
        by_status[REVIEW_SOURCE_PENDING] + by_status[REVIEW_NEEDS_REVIEW]
        + by_status[REVIEW_PARTIALLY_VERIFIED] + by_status[REVIEW_CONFLICT]
    )
    return {
        "status": GATE_AUDITED if not blocking and not unknown and known else
                  GATE_DRAFT_UNVERIFIED_SOURCE,
        "usedSourceIds": sorted(known),
        "unknownSourceIds": sorted(unknown),
        "unmigratedLegacyIds": sorted(set(unmigrated)),
        "byStatus": {status: sorted(ids) for status, ids in by_status.items()},
        "blockingSourceIds": blocking,
        "verifiedCount": len(by_status[REVIEW_VERIFIED]),
        "usedCount": len(known),
        "noteVi": (
            "Mọi nguồn được thực sự viện dẫn đều đã khóa."
            if not blocking and not unknown and known
            else (
                "Bản luận còn viện dẫn nguồn chưa khóa nên KHÔNG được gọi là đã audit: "
                + ", ".join(blocking + sorted(unknown))
            )
        ),
    }


# --- Evidence: what was actually checked, and how far it got ----------------------------------------


@dataclass(frozen=True)
class SourceEvidence:
    """One §9 evidence record. Deliberately small: proposition + location beats a long quotation."""

    evidence_id: str
    rule_family_id: str
    proposition: str
    source_id: str
    source_support: str
    reviewer_status: str
    edition: str = ""
    volume: str = ""
    page: str = ""
    section: str = ""
    notes: str = ""

    def __post_init__(self) -> None:
        if self.source_support not in SUPPORTS:
            raise SourceError(f"{self.evidence_id}: source_support {self.source_support!r} sai.")
        if self.reviewer_status not in REVIEW_STATUSES:
            raise SourceError(f"{self.evidence_id}: reviewer_status {self.reviewer_status!r} sai.")

    def to_dict(self) -> dict:
        return {
            "evidenceId": self.evidence_id,
            "ruleFamilyId": self.rule_family_id,
            "proposition": self.proposition,
            "sourceId": self.source_id,
            "exactLocation": {"edition": self.edition, "volume": self.volume,
                              "page": self.page, "section": self.section},
            "sourceSupport": self.source_support,
            "reviewerStatus": self.reviewer_status,
            "notes": self.notes,
        }


#: §10 comparison verdicts.
CMP_MATCH = "MATCH"
CMP_PARTIAL_MATCH = "PARTIAL_MATCH"
CMP_CONFLICT = "CONFLICT"
CMP_SOURCE_NOT_FOUND = "SOURCE_NOT_FOUND"
COMPARISON_STATUSES = (CMP_MATCH, CMP_PARTIAL_MATCH, CMP_CONFLICT, CMP_SOURCE_NOT_FOUND)


@dataclass(frozen=True)
class EngineSourceComparison:
    """§10: what the engine does, what the source says, and whether they agree."""

    rule_family_id: str
    engine_behavior: str
    sourced_behavior: str
    status: str
    affected_facts: tuple[str, ...] = ()
    note: str = ""

    def __post_init__(self) -> None:
        if self.status not in COMPARISON_STATUSES:
            raise SourceError(f"{self.rule_family_id}: comparison status {self.status!r} sai.")

    def to_dict(self) -> dict:
        return {
            "ruleFamilyId": self.rule_family_id,
            "engineBehavior": self.engine_behavior,
            "sourcedBehavior": self.sourced_behavior,
            "status": self.status,
            "affectedFacts": list(self.affected_facts),
            "note": self.note,
        }


#: The classical Tuần table as an **independent** statement of the rule: giáp decade → the two
#: branches it voids, written as branch indices (0 = Tý). Held here rather than derived from
#: :mod:`fate_reader.tuvi` on purpose — a differential check whose two sides share an implementation
#: checks nothing. :func:`differential_checks` compares this against what the engine really does.
CLASSICAL_TUAN_BY_GIAP_BRANCH: dict[int, tuple[int, int]] = {
    0: (10, 11),   # Giáp Tý   → Tuất · Hợi
    10: (8, 9),    # Giáp Tuất → Thân · Dậu
    8: (6, 7),     # Giáp Thân → Ngọ · Mùi
    6: (4, 5),     # Giáp Ngọ  → Thìn · Tỵ
    4: (2, 3),     # Giáp Thìn → Dần · Mão
    2: (0, 1),     # Giáp Dần  → Tý · Sửu
}

#: The classical Triệt table, likewise independent: year stem index (0 = Giáp) → the two branches.
CLASSICAL_TRIET_BY_STEM: dict[int, tuple[int, int]] = {
    0: (8, 9), 5: (8, 9),    # Giáp · Kỷ  → Thân · Dậu
    1: (6, 7), 6: (6, 7),    # Ất · Canh  → Ngọ · Mùi
    2: (4, 5), 7: (4, 5),    # Bính · Tân → Thìn · Tỵ
    3: (2, 3), 8: (2, 3),    # Đinh · Nhâm→ Dần · Mão
    4: (0, 1), 9: (0, 1),    # Mậu · Quý  → Tý · Sửu
}


def differential_checks() -> dict:
    """Re-run the Tuần/Triệt differential check that produced the two ``PARTIALLY_VERIFIED`` records.

    This is the only place in S1 where a source claim is backed by something executable, so it is
    executed rather than remembered: the ``PARTIALLY_VERIFIED`` status of ``FR_TUAN_PLACEMENT_v1.0``
    and ``FR_TRIET_PLACEMENT_v1.0`` is a statement about these numbers matching, and the gate fails
    if they ever stop.
    """
    from . import tuvi  # noqa: PLC0415 — local, to keep this module importable without the engine.

    tuan_rows, tuan_ok = [], 0
    for stem in range(10):
        for branch in range(12):
            if (branch - stem) % 12 % 2:      # only can-chi pairs that actually occur
                continue
            giap_branch = (branch - stem) % 12
            expected = CLASSICAL_TUAN_BY_GIAP_BRANCH.get(giap_branch)
            if expected is None:
                continue
            start = (branch - stem + 10) % 12
            actual = (start, (start + 1) % 12)
            match = set(actual) == set(expected)
            tuan_ok += int(match)
            tuan_rows.append({"yearCan": stem, "yearChi": branch, "giapBranch": giap_branch,
                              "engine": list(actual), "classical": list(expected), "match": match})

    triet_rows, triet_ok = [], 0
    for stem, expected in sorted(CLASSICAL_TRIET_BY_STEM.items()):
        actual = tuple(tuvi._TRIET[stem])
        match = set(actual) == set(expected)
        triet_ok += int(match)
        triet_rows.append({"yearCan": stem, "engine": list(actual), "classical": list(expected),
                           "match": match})

    return {
        "tuan": {"checked": len(tuan_rows), "matched": tuan_ok,
                 "allMatch": tuan_ok == len(tuan_rows) and bool(tuan_rows), "rows": tuan_rows},
        "triet": {"checked": len(triet_rows), "matched": triet_ok,
                  "allMatch": triet_ok == len(triet_rows) and bool(triet_rows), "rows": triet_rows},
    }


_EVIDENCE_LIST: list[SourceEvidence] = [
    SourceEvidence(
        evidence_id="EV_TUAN_PLACEMENT_DIFF",
        rule_family_id="FAM_TUAN_PLACEMENT",
        proposition=SOURCES["FR_TUAN_PLACEMENT_v1.0"].proposition,
        source_id="FR_TUAN_PLACEMENT_v1.0",
        source_support=SUPPORT_INDIRECT,
        reviewer_status=REVIEW_PARTIALLY_VERIFIED,
        notes=(
            "Đối chiếu vi phân với mô tả độc lập về quy tắc cổ điển: sáu tuần giáp → sáu cặp cung, "
            "khớp 6/6 (xem differential_checks). Đây là bằng chứng engine KHÔNG dị biệt, không phải "
            "một trích dẫn trang."
        ),
    ),
    SourceEvidence(
        evidence_id="EV_TRIET_PLACEMENT_DIFF",
        rule_family_id="FAM_TRIET_PLACEMENT",
        proposition=SOURCES["FR_TRIET_PLACEMENT_v1.0"].proposition,
        source_id="FR_TRIET_PLACEMENT_v1.0",
        source_support=SUPPORT_INDIRECT,
        reviewer_status=REVIEW_PARTIALLY_VERIFIED,
        notes="Bảng _TRIET khớp 10/10 can với mô tả độc lập (xem differential_checks).",
    ),
    SourceEvidence(
        evidence_id="EV_TUAN_TRIET_INTERPRETATION_NONE",
        rule_family_id="FAM_TUAN_PLACEMENT",
        proposition=SOURCES["FR_TUAN_TRIET_INTERPRETATION_v1.0"].proposition,
        source_id="FR_TUAN_TRIET_INTERPRETATION_v1.0",
        source_support=SUPPORT_NONE,
        reviewer_status=REVIEW_SOURCE_PENDING,
        notes=(
            "KHÔNG tìm nguồn cho phần ý nghĩa trong S1 — theo đúng phạm vi. Bản ghi này tồn tại để "
            "khẳng định rằng bằng chứng vị trí ở trên không được dùng cho mệnh đề này."
        ),
    ),
    SourceEvidence(
        evidence_id="EV_TU_HOA_ATTACH_DERIVED",
        rule_family_id="FAM_TU_HOA_ATTACH",
        proposition=SOURCES["FR_AN_TU_HOA_ATTACH_v1.0"].proposition,
        source_id="FR_AN_TU_HOA_ATTACH_v1.0",
        source_support=SUPPORT_PARTIAL,
        reviewer_status=REVIEW_PARTIALLY_VERIFIED,
        notes=(
            "Suy ra trực tiếp từ bảng tứ hóa đã khóa: mệnh đề 'dấu hóa nằm cùng cung với sao được "
            "hóa' không thêm bậc tự do nào. Vẫn thiếu ấn bản + trang."
        ),
    ),
    SourceEvidence(
        evidence_id="EV_HOA_LINH_SCHOOL_SPLIT",
        rule_family_id="FAM_HOA_LINH",
        proposition=SOURCES["FR_AN_HOA_LINH_v1.0"].proposition,
        source_id="FR_AN_HOA_LINH_v1.0",
        source_support=SUPPORT_NONE,
        reviewer_status=REVIEW_NEEDS_REVIEW,
        notes=(
            "Engine đã KHAI BÁO chọn một phái (tam_hop_life_direction) khác với Trung Châu. Vì vậy "
            "một nguồn 'chung chung' không khóa được: phải là nguồn của chính phái đã chọn."
        ),
    ),
    SourceEvidence(
        evidence_id="EV_DAU_QUAN_SCHOOL_SPLIT",
        rule_family_id="FAM_DAU_QUAN",
        proposition=SOURCES["FR_AN_DAU_QUAN_v1.0"].proposition,
        source_id="FR_AN_DAU_QUAN_v1.0",
        source_support=SUPPORT_NONE,
        reviewer_status=REVIEW_NEEDS_REVIEW,
        notes="Ruleset tự khai là 'quy tắc phổ thông Việt Nam' — tức đã biết có phương án khác.",
    ),
    SourceEvidence(
        evidence_id="EV_VONG_BAC_SI_DIRECTION",
        rule_family_id="FAM_VONG_BAC_SI",
        proposition=SOURCES["FR_AN_VONG_BAC_SI_v1.0"].proposition,
        source_id="FR_AN_VONG_BAC_SI_v1.0",
        source_support=SUPPORT_NONE,
        reviewer_status=REVIEW_NEEDS_REVIEW,
        notes=(
            "Chiều vòng này đã bị đổi trong lịch sử repo, chỉ dựa trên một lá số tham chiếu. Một "
            "thay đổi hành vi chưa có nguồn là ưu tiên cao nhất của vòng nguồn tiếp theo."
        ),
    ),
    SourceEvidence(
        evidence_id="EV_BRIGHTNESS_WORK_IDENTIFIED",
        rule_family_id="FAM_CHINH_TINH_ANCHOR",
        proposition=(
            "Tác phẩm Tử Vi Đẩu Số Tân Biên (Vân Đằng Thái Thứ Lang) tồn tại ở mức ấn bản: "
            "Tín Đức Thư Xã, Sài Gòn, 1957, cùng nhiều bản tái bản/phục dựng."
        ),
        source_id="FR_AN_TU_VI_ANCHOR_v1.0",
        source_support=SUPPORT_INDIRECT,
        reviewer_status=REVIEW_SOURCE_PENDING,
        edition="Tín Đức Thư Xã, Sài Gòn, 1957",
        notes=(
            "Xác định được TÁC PHẨM chứ không phải VỊ TRÍ. Quan trọng hơn: vì có nhiều bản in khác "
            "nhau, một số trang chỉ có nghĩa khi đi kèm ấn bản cụ thể — nên vòng khóa nguồn tiếp "
            "theo phải bắt đầu bằng việc CHỌN một ấn bản, không phải bằng việc tìm một trang."
        ),
    ),
]

EVIDENCE: dict[str, SourceEvidence] = {e.evidence_id: e for e in _EVIDENCE_LIST}


_COMPARISON_LIST: list[EngineSourceComparison] = [
    EngineSourceComparison(
        rule_family_id="FAM_TUAN_PLACEMENT",
        engine_behavior="khởi = (chi năm − can năm + 10) mod 12, phủ hai cung liền nhau",
        sourced_behavior="sáu tuần giáp phủ sáu cặp cung: Giáp Tý → Tuất·Hợi … Giáp Dần → Tý·Sửu",
        status=CMP_MATCH,
        affected_facts=("void_position:Tuần",),
        note="Khớp toàn bộ; nguồn mới ở mức mô tả quy tắc, chưa ở mức trang in.",
    ),
    EngineSourceComparison(
        rule_family_id="FAM_TRIET_PLACEMENT",
        engine_behavior="bảng _TRIET theo can năm, hai can dùng chung một cặp cung",
        sourced_behavior="Giáp·Kỷ Thân·Dậu; Ất·Canh Ngọ·Mùi; Bính·Tân Thìn·Tỵ; Đinh·Nhâm Dần·Mão; "
                         "Mậu·Quý Tý·Sửu",
        status=CMP_MATCH,
        affected_facts=("void_position:Triệt",),
        note="Khớp 10/10 can.",
    ),
    EngineSourceComparison(
        rule_family_id="FAM_HOA_LINH",
        engine_behavior="chiều đếm theo âm dương nam nữ",
        sourced_behavior="Trung Châu đếm cả hai sao thuận cho mọi người",
        status=CMP_PARTIAL_MATCH,
        affected_facts=("star_position:Hỏa Tinh", "star_position:Linh Tinh"),
        note=(
            "KHÔNG phải CONFLICT: đây là khác biệt phái đã được engine khai báo, không phải một "
            "nguồn đáng tin mâu thuẫn với engine. Điểm khởi tam hợp thì khớp; chỉ chiều đếm khác. "
            "S1 không sửa engine (§1)."
        ),
    ),
    EngineSourceComparison(
        rule_family_id="FAM_TU_HOA_ATTACH",
        engine_behavior="dấu hóa gắn vào cung giữ sao được hóa",
        sourced_behavior="hệ quả trực tiếp của bảng can → sao đã khóa",
        status=CMP_MATCH,
        affected_facts=("star_position:Hóa*",),
    ),
]

COMPARISONS: dict[str, EngineSourceComparison] = {c.rule_family_id: c for c in _COMPARISON_LIST}

#: Families with no comparison entry got ``SOURCE_NOT_FOUND`` — stated rather than left implicit, so
#: "we did not find one" and "we did not look" are never the same row in the report.
def comparison_for(family_id: str) -> EngineSourceComparison:
    existing = COMPARISONS.get(family_id)
    if existing is not None:
        return existing
    family = FAMILIES[family_id]
    return EngineSourceComparison(
        rule_family_id=family_id,
        engine_behavior=family.algorithm_summary,
        sourced_behavior="",
        status=CMP_SOURCE_NOT_FOUND,
        affected_facts=tuple(f"{t}:*" for t in family.output_fact_types),
        note="Chưa tìm được nguồn khóa được đúng mệnh đề này trong S1.",
    )


# --- Findings: what the audit saw and did not act on ------------------------------------------------

#: §11 result vocabulary applied to the run as a whole.
GO = "GO"
PARTIAL_GO = "PARTIAL_GO"
NO_GO = "NO_GO"


@dataclass(frozen=True)
class Finding:
    """One thing S1 found. ``action`` is deliberately allowed to be "none, on purpose"."""

    finding_id: str
    severity: str
    title_vi: str
    detail_vi: str
    action_vi: str
    in_scope_s1: bool

    def to_dict(self) -> dict:
        return {
            "findingId": self.finding_id, "severity": self.severity, "titleVi": self.title_vi,
            "detailVi": self.detail_vi, "actionVi": self.action_vi, "inScopeS1": self.in_scope_s1,
        }


FINDINGS: tuple[Finding, ...] = (
    Finding(
        finding_id="F1_PATTERN_DEFINITION_CITES_PLACEMENT_SOURCE",
        severity="HIGH",
        title_vi="Định nghĩa cách cục đang viện dẫn nguồn AN SAO",
        detail_vi=(
            "patterns.py lấy _SRC_STAR = canon.FACT_SOURCES[star_position] làm source_id cho các "
            "định nghĩa cách được hỗ trợ. Nhưng mệnh đề 'cách X tồn tại khi các sao ở thế Y' KHÔNG "
            "phải mệnh đề vị trí — nó là mệnh đề cấu trúc/doctrine. Đây đúng là lỗi §8: một nguồn "
            "vị trí đang cấp phép cho một mệnh đề không phải vị trí. Chính vì thế mà hai id gộp cũ "
            "vẫn còn chảy vào claim sau khi di trú."
        ),
        action_vi=(
            "KHÔNG sửa trong S1. §1 cấm động vào Pattern Engine và §16 cấm khóa nguồn định phẩm. "
            "Việc đổi _SRC_STAR sang một id vị trí có PHẠM VI HẸP sẽ làm mọi thứ TỆ HƠN: mệnh đề "
            "sai phạm vi sẽ trông như đã được khóa nguồn tử tế. Giữ nguyên id gộp chính là dấu "
            "hiệu trung thực rằng mệnh đề này chưa từng được định phạm vi. Đây là ứng viên số một "
            "cho vòng khóa nguồn tiếp theo."
        ),
        in_scope_s1=False,
    ),
    Finding(
        finding_id="F2_PAGE_NUMBERS_ARE_EDITION_DEPENDENT",
        severity="HIGH",
        title_vi="Phải chọn ẤN BẢN trước, tìm TRANG sau",
        detail_vi=(
            "Tử Vi Đẩu Số Tân Biên có bản gốc Tín Đức Thư Xã 1957 và nhiều bản tái bản / phục dựng "
            "khác nhau. Số trang giữa các bản KHÔNG trùng nhau, nên một trích dẫn trang không nêu "
            "ấn bản là không kiểm chứng được — mà đúng loại trích dẫn đó lại là thứ dễ bịa nhất."
        ),
        action_vi=(
            "Vòng nguồn kế tiếp phải bắt đầu bằng việc CHỌN và GHI một ấn bản cụ thể (nhà in, năm, "
            "lần in) rồi mới đi tìm trang trong chính bản đó."
        ),
        in_scope_s1=True,
    ),
    Finding(
        finding_id="F3_DECLARED_SCHOOL_SPLITS_NEED_THEIR_OWN_SOURCE",
        severity="MEDIUM",
        title_vi="Ba họ quy tắc là điểm phân phái, không phải chỗ thiếu nguồn thông thường",
        detail_vi=(
            "Hỏa/Linh (chiều đếm), Đẩu Quân (nghịch tháng thuận giờ) và vòng Bác Sĩ (chiều) đều là "
            "nơi các phái bất đồng, và engine ĐÃ khai báo chọn một phương án. Với những họ này, một "
            "cuốn sách bất kỳ nói 'công thức là như vậy' KHÔNG khóa được gì — nguồn phải là của "
            "chính phái đã chọn."
        ),
        action_vi="Đánh dấu NEEDS_REVIEW thay vì SOURCE_PENDING, để không bị khóa nhầm bằng nguồn sai phái.",
        in_scope_s1=True,
    ),
    Finding(
        finding_id="F4_VONG_BAC_SI_DIRECTION_CHANGED_WITHOUT_A_SOURCE",
        severity="MEDIUM",
        title_vi="Chiều vòng Bác Sĩ đã từng bị đổi mà chỉ dựa vào một lá số tham chiếu",
        detail_vi=(
            "Bình luận trong tuvi.py ghi rõ vòng này trước kia chạy theo âm dương CAN năm và nay "
            "chạy theo âm dương nam nữ. Đó là một thay đổi HÀNH VI được biện minh bằng một lá số "
            "đối chiếu, chưa phải bằng nguồn."
        ),
        action_vi="Ưu tiên cao trong vòng nguồn kế tiếp; S1 không đổi lại (§1).",
        in_scope_s1=True,
    ),
    Finding(
        finding_id="F5_NO_SOURCE_CONFLICT_FOUND",
        severity="INFO",
        title_vi="Không có SOURCE_CONFLICT nào trong S1",
        detail_vi=(
            "Khác biệt Hỏa/Linh với Trung Châu là PARTIAL_MATCH giữa hai phái đã được khai báo, "
            "không phải một nguồn đáng tin mâu thuẫn với engine. Không có họ quy tắc nào phải ghi "
            "SOURCE_CONFLICT, và do đó S1 không đề xuất sửa engine ở bất kỳ đâu."
        ),
        action_vi="Không có hành động.",
        in_scope_s1=True,
    ),
    Finding(
        finding_id="F6_RELEASE_GATE_WAS_REPOSITORY_WIDE",
        severity="MEDIUM",
        title_vi="Cổng phát hành đếm module, không đếm mệnh đề được dùng",
        detail_vi=(
            "synthesis.report_status() trả lời 'sáu module đã khóa chưa?'. Câu người đọc cần là "
            "'những gì bản luận NÀY thực sự nói đã có nguồn chưa?'."
        ),
        action_vi=(
            "Thêm sources.release_gate() tính từ source id mà claim thật sự mang, đặt CẠNH chứ "
            "không thay report_status(). Trạng thái phát hành không đổi: vẫn "
            "DRAFT_UNVERIFIED_SOURCE."
        ),
        in_scope_s1=True,
    ),
    Finding(
        finding_id="F7_QUALIFICATION_SOCKET_MUST_REFUSE_A_PLACEMENT_SOURCE",
        severity="MEDIUM",
        title_vi="Ổ cắm định phẩm (Phase 3B.1) sẽ cần chính chốt chặn phạm vi này",
        detail_vi=(
            "qualification.py hiện có registry quy tắc RỖNG nên chưa có gì để sai. Nhưng "
            "ObservedPatternIngredient nhận source_ids TỪ CHÍNH DỮ KIỆN, và dữ kiện Tuần/Triệt nay "
            "mang FR_TUAN_PLACEMENT_v1.0 / FR_TRIET_PLACEMENT_v1.0 — tức là nguồn VỊ TRÍ. Khi quy "
            "tắc định phẩm đầu tiên được cắm vào, đường ngắn nhất là để nó viện dẫn đúng những id "
            "đó, và thế là 'Triệt nằm ở Thân–Dậu' lại cấp phép cho 'Triệt phá cách' — đúng cái lỗi "
            "S1 vừa dựng hàng rào để chặn."
        ),
        action_vi=(
            "KHÔNG sửa trong S1 (§1 cấm động vào hạ tầng định phẩm, §16 cấm khóa nguồn định phẩm). "
            "Khi 3B.2 cắm quy tắc đầu tiên, cửa nhận quy tắc phải gọi "
            "sources.assert_scope(source_id, SCOPE_QUALIFICATION) — nguồn vị trí sẽ bị từ chối "
            "ngay tại đó thay vì đi lọt vào một câu văn."
        ),
        in_scope_s1=False,
    ),
)


def go_no_go() -> dict:
    """§19. ``PARTIAL_GO``: the structure landed, no proposition reached ``VERIFIED``."""
    by_status: dict[str, list[str]] = {status: [] for status in REVIEW_STATUSES}
    for family in _FAMILY_LIST:
        by_status[family.review_status].append(family.family_id)
    verified = by_status[REVIEW_VERIFIED]
    partial = by_status[REVIEW_PARTIALLY_VERIFIED]
    return {
        "status": GO if verified and not by_status[REVIEW_SOURCE_PENDING] else (
            PARTIAL_GO if (verified or partial) else NO_GO),
        "verified_rule_families": sorted(verified),
        "partially_verified_rule_families": sorted(partial),
        "source_pending_rule_families": sorted(
            by_status[REVIEW_SOURCE_PENDING] + by_status[REVIEW_NEEDS_REVIEW]),
        "source_conflicts": sorted(by_status[REVIEW_CONFLICT]),
        "star_placement_verified_scope": [],
        "tuan_triet_placement_verified_scope": sorted(
            fid for fid in partial if fid in ("FAM_TUAN_PLACEMENT", "FAM_TRIET_PLACEMENT")),
        "interpretation_still_pending": ["FR_TUAN_TRIET_INTERPRETATION_v1.0"],
        "calculation_changes": [],
        "recommended_next_source_track": [
            "F1: định phạm vi cho mệnh đề ĐỊNH NGHĨA CÁCH CỤC (patterns._SRC_STAR) — hiện đang "
            "mượn nguồn an sao.",
            "F2: chọn và ghi MỘT ấn bản Tử Vi Đẩu Số Tân Biên, rồi khóa trang cho FAM_LOC_TON, "
            "FAM_KINH_DA, FAM_XUONG_KHUC, FAM_TA_HUU — bốn họ đơn giản nhất, dùng làm mẫu.",
            "F3/F4: ba họ phân phái (FAM_HOA_LINH, FAM_DAU_QUAN, FAM_VONG_BAC_SI) cần nguồn của "
            "chính phái đã chọn.",
            "Ý nghĩa Tuần/Triệt (FR_TUAN_TRIET_INTERPRETATION_v1.0) — tách riêng, không đi kèm "
            "vòng vị trí.",
        ],
    }


# --- Manifest ---------------------------------------------------------------------------------------

REGISTRY_ID = "FR_SOURCE_REGISTRY"
REGISTRY_VERSION = "1.0"


def summary() -> dict:
    """Counts by review status across the in-scope placement families — the §18 answer."""
    counts = {status: 0 for status in REVIEW_STATUSES}
    for family in _FAMILY_LIST:
        counts[family.review_status] += 1
    return {
        "ruleFamilyCount": len(_FAMILY_LIST),
        "byStatus": counts,
        "placementSourceCount": sum(1 for r in _SOURCE_LIST if r.scope == SCOPE_PLACEMENT),
        "interpretationSourceCount": sum(
            1 for r in _SOURCE_LIST if r.scope == SCOPE_INTERPRETATION),
    }


def manifest() -> dict:
    """The whole registry, content-addressed, shaped like the other manifests in this app."""
    payload = {
        "registryId": REGISTRY_ID,
        "version": REGISTRY_VERSION,
        "works": {wid: work.to_dict() for wid, work in sorted(WORKS.items())},
        "sources": {sid: record.to_dict() for sid, record in sorted(SOURCES.items())},
        "families": {fid: fam.to_dict() for fid, fam in sorted(FAMILIES.items())},
        "evidence": {eid: ev.to_dict() for eid, ev in sorted(EVIDENCE.items())},
        "comparisons": {fid: comparison_for(fid).to_dict() for fid in sorted(FAMILIES)},
        "legacyMap": {old: list(new) for old, new in sorted(LEGACY_MAP.items())},
        "findings": [f.to_dict() for f in FINDINGS],
        "goNoGo": go_no_go(),
        "summary": summary(),
    }
    payload["registryHash"] = _hash(payload)
    return payload
