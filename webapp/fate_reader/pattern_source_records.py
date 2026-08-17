"""The S2 findings themselves — one audit record per registry entry, and the works behind them.

Split from :mod:`fate_reader.pattern_sources` on purpose: that module is the *mechanism* (scopes,
the guard, how a status is derived) and this one is the *evidence*. A finding changes when someone
reads a book; the mechanism should not have to be touched when they do.

Read this as a ledger, not as astrology. Nothing here decides whether a cách cục is on a chart:
:mod:`fate_reader.patterns` did that before S2 and does exactly the same thing after it. Where a
source and the engine disagree, the record says so and stops. **No definition was edited, repointed
or repaired**, because the moment a provenance pass is allowed to adjust the engine to agree with
what it found, it stops being evidence about the engine and becomes a second opinion inside it.

**Why almost nothing is VERIFIED.** Verification needs an edition and a page, and a page needs a
printed book in hand. What this pass could establish without one is exact and worth having:

* which propositions the engine is actually making (extracted from the registry, not restated);
* that the source all thirteen supported definitions cite cannot support any of them;
* which classical text does define each name, in which section, and in what words;
* and — the substantial result — that where the classical text *does* define these names, it
  almost always names a **target palace** (命) or a **branch** that the engine does not require.

The tiers below are load-bearing. The 全書 quotations come from a searchable transcription with the
section identified but **no edition and no page**, so they are recorded as
:data:`~fate_reader.pattern_sources.TIER_PRIMARY` evidence that still cannot verify anything — the
constructor enforces that, rather than trusting this docstring.
"""

from __future__ import annotations

from . import pattern_sources as ps, patterns as pt, sources as src

_ZWDS = "PATTERN_DEFINITION_ZWDS_QUANSHU_v1"
_VDTTL = "PATTERN_DEFINITION_VDTTL_TVDSTB_v1"
_ZHONGZHOU = "PATTERN_DEFINITION_ZHONGZHOU_v1"

#: Titles and authors come from S1's ``WORKS`` table, not from a second copy of the bibliography —
#: the proposed source records carry a ``work_id``, so there is exactly one place a title is spelled.
_WORK_OF = {source_id: ps.PROPOSED_SOURCES[source_id].work_id for source_id in (_ZWDS, _VDTTL,
                                                                               _ZHONGZHOU)}
_TITLES = {source_id: src.WORKS[work_id].title for source_id, work_id in _WORK_OF.items()}
_AUTHORS = {source_id: src.WORKS[work_id].author for source_id, work_id in _WORK_OF.items()}

SCHOOL_SANHE = "Tam Hợp phái (三合派) — văn bản 全書"
SCHOOL_VN_TTL = "Việt Nam — dòng Vân Đằng Thái Thứ Lang"
SCHOOL_ZHONGZHOU = "Trung Châu phái (中州派)"

_URL_ZWDS1 = "https://zh.wikisource.org/zh-hant/紫微斗數全書/卷一"
_URL_ZWDS2 = "https://zh.wikisource.org/zh-hant/紫微斗數全書/卷二"
_URL_ZWDS3 = "https://zh.wikisource.org/zh-hant/紫微斗數全書/卷三"
_URL_VDTTL = "https://archive.org/details/TuViDdauSoTanBien-VDThaiThuLang-DV"
_URL_WTZ = "https://github.com/lesternkgmailcom/ziwei-tingzhi"

#: Why no 全書 citation here can verify anything yet, spelled out once and attached to every record
#: that leans on it. The transcription is the primary text and names its 卷/篇, but it is not an
#: edition and it has visible defects — two of which this audit hit directly (giáp Không Kiếp and
#: Phủ Tướng triều viên).
_TRANSCRIPTION_CAVEAT = (
    "Bản chuyển tự Wikisource: đúng là chính văn và có tên thiên/quyển, nhưng KHÔNG khóa được vào "
    "một ấn bản in nào và có lỗi chuyển tự đã thấy rõ. Chưa đủ để VERIFIED — cần đối chiếu bản in "
    "(xem s2_edition_candidates.json)."
)


def _evidence(evidence_id: str, pattern_id: str, proposition: str, source_id: str,
              page_or_section: str, school: str, support: str, tier: str,
              states_geometry: bool, notes: str, urls: tuple[str, ...]
              ) -> ps.PatternDefinitionEvidence:
    """One record. ``edition``/``publisher``/``year`` stay empty until someone holds the book.

    They are left blank rather than filled with a plausible printing precisely because the
    constructor treats an empty edition as disqualifying for ``VERIFIED`` — an invented one would
    pass the gate and quietly turn a lead into an authority.
    """
    return ps.PatternDefinitionEvidence(
        evidence_id=evidence_id,
        pattern_id=pattern_id,
        proposition=proposition,
        source_id=source_id,
        title=_TITLES[source_id],
        author=_AUTHORS[source_id],
        edition="",
        publisher="",
        publication_year="",
        page_or_section=page_or_section,
        school=school,
        support=support,
        evidence_tier=tier,
        reviewer_status=ps.REVIEW_NEEDS_REVIEW,
        states_geometry=states_geometry,
        notes=notes,
        urls=urls,
    )


def _primary(evidence_id, pattern_id, proposition, page_or_section, support, states_geometry,
             notes="", url=_URL_ZWDS3) -> ps.PatternDefinitionEvidence:
    return _evidence(evidence_id, pattern_id, proposition, _ZWDS, page_or_section, SCHOOL_SANHE,
                     support, ps.TIER_PRIMARY, states_geometry,
                     (notes + " " if notes else "") + _TRANSCRIPTION_CAVEAT, (url,))


def _zhongzhou(evidence_id, pattern_id, proposition, page_or_section, support, states_geometry,
               notes="") -> ps.PatternDefinitionEvidence:
    return _evidence(evidence_id, pattern_id, proposition, _ZHONGZHOU, page_or_section,
                     SCHOOL_ZHONGZHOU, support, ps.TIER_SECONDARY, states_geometry,
                     notes or "Bản chuyển tự số hóa của trước tác Vương Đình Chi; chưa khóa ấn bản.",
                     (_URL_WTZ,))


def _van_dang(evidence_id, pattern_id, proposition, page_or_section, support, states_geometry,
              notes="") -> ps.PatternDefinitionEvidence:
    return _evidence(evidence_id, pattern_id, proposition, _VDTTL, page_or_section, SCHOOL_VN_TTL,
                     support, ps.TIER_SECONDARY, states_geometry,
                     notes or ("Bản scan Internet Archive, OCR nhiều lỗi dấu; số mục theo bản scan, "
                               "chưa khóa ấn bản in."),
                     (_URL_VDTTL,))


def _stars(pattern_id: str) -> tuple[str, ...]:
    """The engine's own star set, used when a source agrees on the members but not the geometry."""
    return pt.DEFINITIONS[pattern_id].required_stars


_MENH_ANCHOR = "cung đích phải là Mệnh (cách cổ điển neo vào Mệnh, không phải trục bất kỳ)"


# --- Group A: the thirteen the engine scans -------------------------------------------------------

AUDITS: list[ps.PatternDefinitionAudit] = [
    ps.PatternDefinitionAudit(
        pattern_id="TU_PHU_VU_TUONG",
        sourced=ps.SourcedDefinition(
            pattern_id="TU_PHU_VU_TUONG",
            required_stars=_stars("TU_PHU_VU_TUONG"),
            geometry=ps.GEOM_STAR_FAMILY_ONLY,
            positional_conditions=(_MENH_ANCHOR,),
            named_forms=("Tử Phủ Vũ Tướng hội hợp (Vân Đằng)",),
            evidence_ids=("EV_TPVT_1", "EV_TPVT_2"),
            note=("Không tìm thấy hợp thành 紫府武相 trong 全書. Vân Đằng có gọi tên bộ này, nhưng "
                  "'hội hợp' của ông nghĩa là ĐỒNG CUNG **hoặc** chiếu lẫn nhau — rộng hơn và khác "
                  "với một hình học duy nhất."),
        ),
        evidence=(
            _primary("EV_TPVT_1", "TU_PHU_VU_TUONG",
                     "Không có mệnh đề nào trong 全書 định nghĩa một cách bốn sao tên 紫府武相; "
                     "chính văn chỉ nói 「紫微天府全依輔弼之功」 (Tử–Phủ nhờ Tả Hữu).",
                     "卷一《太微賦》; 卷三〈論諸星同垣各司所宜〉", ps.SUPPORT_NONE, False,
                     "Tìm cả ba quyển, không thấy hợp thành 紫府武相.", _URL_ZWDS1),
            _van_dang("EV_TPVT_2", "TU_PHU_VU_TUONG",
                      "「Mệnh: Tử, Phủ, Vũ, Tướng hội hợp」 — và 'hội hợp' được ông định nghĩa là "
                      "nhiều sao gặp nhau tại cùng một cung HAY chiếu lẫn nhau.",
                      "§§2.9, 17.1, 17.4 (bản scan)", ps.SUPPORT_PARTIAL, False),
        ),
        recommended_action=(
            "Nguồn duy nhất tìm được neo bộ này vào MỆNH và không chốt một hình học; engine quét "
            "mọi trục của bàn và không neo cung nào. Cần review: đây là 'bộ sao' hay 'cách cục'?"),
        product_decision=("Tử Phủ Vũ Tướng: quyết định gọi đây là star family hay cách cục, và có "
                          "neo vào Mệnh không"),
    ),
    ps.PatternDefinitionAudit(
        pattern_id="SAT_PHA_THAM",
        sourced=ps.SourcedDefinition(
            pattern_id="SAT_PHA_THAM",
            required_stars=_stars("SAT_PHA_THAM"),
            geometry=pt.GEOM_PALACE_TRINE,
            named_forms=("殺破狼 組合",),
            evidence_ids=("EV_SPT_1", "EV_SPT_2"),
            note=("Vương Đình Chi: ba sao này VĨNH VIỄN hội chiếu nhau ở tam hợp — nên đây là một "
                  "TỔ HỢP CỐ ĐỊNH của hệ sao, không phải một cấu hình hiếm gặp cần dò. Hệ quả cho "
                  "engine: phát hiện được nó gần như luôn đúng, và vì thế nói lên rất ít."),
        ),
        evidence=(
            _primary("EV_SPT_1", "SAT_PHA_THAM",
                     "Không tìm thấy hợp thành 殺破狼 trong 全書; ba sao được bàn riêng lẻ.",
                     "卷一; 卷三", ps.SUPPORT_NONE, False, "", _URL_ZWDS1),
            _zhongzhou("EV_SPT_2", "SAT_PHA_THAM",
                       "「這三顆星曜永遠在三方會照，稱為『殺破狼』的組合。」 — Thất Sát, Phá Quân, "
                       "Tham Lang luôn hội chiếu nhau qua TAM HỢP; đó là tên gọi của tổ hợp.",
                       "〈星曜雜談〉", ps.SUPPORT_DIRECT, True),
        ),
        recommended_action=(
            "Nguồn nói TAM HỢP; engine dùng tam hợp + xung chiếu (6 cung). Khác biệt hình học phải "
            "được review — và cần cân nhắc rằng một tổ hợp cố định thì 'phát hiện' không mang tin."),
    ),
    ps.PatternDefinitionAudit(
        pattern_id="CO_NGUYET_DONG_LUONG",
        sourced=ps.SourcedDefinition(
            pattern_id="CO_NGUYET_DONG_LUONG",
            required_stars=_stars("CO_NGUYET_DONG_LUONG"),
            geometry=pt.GEOM_PALACE_TRINE,
            positional_conditions=("Mệnh phải ở Dần hoặc Thân (命在寅申方論)",),
            named_forms=("機月同梁作吏人",),
            evidence_ids=("EV_CNDL_1", "EV_CNDL_2", "EV_CNDL_3"),
            note=("Đây là chỗ chính văn nói rõ nhất, và cũng là khác biệt lớn nhất với engine: "
                  "chính văn RÀNG BUỘC cung Mệnh ở Dần/Thân, engine không ràng buộc gì."),
        ),
        evidence=(
            _primary("EV_CNDL_1", "CO_NGUYET_DONG_LUONG",
                     "「七殺破軍宜出外，機月同梁作吏人。」 — câu phú chỉ kể tên bốn sao, KHÔNG nói "
                     "hình học.",
                     "卷一《斗數骨髓賦》", ps.SUPPORT_PARTIAL, False, "", _URL_ZWDS1),
            _primary("EV_CNDL_2", "CO_NGUYET_DONG_LUONG",
                     "「機月同梁作吏人，命在寅申方論。」 — chỉ luận cách này khi cung Mệnh ở Dần "
                     "hoặc Thân.",
                     "卷三〈論諸星同垣各司所宜〉", ps.SUPPORT_DIRECT, True),
            _zhongzhou("EV_CNDL_3", "CO_NGUYET_DONG_LUONG",
                       "Bốn cấu trúc cụ thể, đều nằm trên tam hợp Dần–Ngọ–Tuất hoặc Thân–Tý–Thìn "
                       "(vd: Đồng–Lương tại Dần, Thái Âm tại Tuất, Thiên Cơ tại Ngọ).",
                       "《格局論 5-5》〈機月同梁作吏人〉", ps.SUPPORT_DIRECT, True),
        ),
        recommended_action=(
            "ENGINE_SOURCE_MISMATCH rõ nhất của đợt này: chính văn đòi Mệnh tại Dần/Thân và hình "
            "học tam hợp; engine không đòi điều kiện vị trí nào và dùng tam hợp + xung chiếu. "
            "KHÔNG sửa trong S2 — đề xuất cho phase semantic correction."),
    ),
    ps.PatternDefinitionAudit(
        pattern_id="KHONG_KIEP_DONG_CUNG",
        sourced=ps.SourcedDefinition(
            pattern_id="KHONG_KIEP_DONG_CUNG",
            evidence_ids=("EV_KKDC_1", "EV_KKDC_2"),
            note=("Chính văn có luật AN SAO (giờ Tý thì Kiếp–Không đều tại Hợi, giờ Ngọ đều tại "
                  "Tỵ) và có lời bàn về hai sao thủ Thân/Mệnh — nhưng không có tên cách 空劫同宮格. "
                  "Luật an sao là scope STAR_PLACEMENT, đúng thứ S2 nói là không dùng được ở đây."),
        ),
        evidence=(
            _primary("EV_KKDC_1", "KHONG_KIEP_DONG_CUNG",
                     "「二星守身命……二星俱不宜見」 — có lời bàn về hai sao thủ Thân/Mệnh, nhưng "
                     "không đặt tên cách cho việc hai sao đồng cung.",
                     "卷一〈問天空地劫所主若何〉", ps.SUPPORT_NONE, False, "", _URL_ZWDS1),
            _primary("EV_KKDC_2", "KHONG_KIEP_DONG_CUNG",
                     "「如子時生者劫空俱在亥宮……若午時生者，劫空俱在巳上安之。」 — đây là luật AN "
                     "SAO, không phải định nghĩa cách cục.",
                     "卷二〈天空地劫訣〉", ps.SUPPORT_NONE, False,
                     "Ghi lại đúng để cho thấy: cái tìm được là nguồn an sao, và nó không thể dùng "
                     "làm nguồn định nghĩa — chính là lỗi phạm trù S1 phát hiện.", _URL_ZWDS2),
        ),
        classification=ps.CLASS_UNRESOLVED,
        recommended_action=(
            "Không tìm thấy tên cách trong chính văn. Cân nhắc phân loại lại thành trạng thái mô "
            "tả (hai sao đồng cung) thay vì một cách cục có tên."),
        product_decision=("Không Kiếp / Hỏa Linh đồng cung: là 'cách cục' hay chỉ là trạng thái "
                          "mô tả?"),
    ),
    ps.PatternDefinitionAudit(
        pattern_id="HOA_LINH_DONG_CUNG",
        sourced=ps.SourcedDefinition(
            pattern_id="HOA_LINH_DONG_CUNG",
            evidence_ids=("EV_HLDC_1", "EV_HLDC_2"),
            note=("「火鈴相遇」 không đồng nghĩa dứt khoát với 同宮, và cách có tên mà cả chính văn "
                  "lẫn Trung Châu công nhận là 火鈴**夾**命 — một hình học khác hẳn."),
        ),
        evidence=(
            _primary("EV_HLDC_1", "HOA_LINH_DONG_CUNG",
                     "「火鈴相遇名振諸邦」 — 'tương ngộ' không xác định là đồng cung; không có tên "
                     "cách 火鈴同宮格.",
                     "卷三〈論諸星同垣各司所宜〉", ps.SUPPORT_NONE, False),
            _zhongzhou("EV_HLDC_2", "HOA_LINH_DONG_CUNG",
                       "Cặp Hỏa–Linh được kể trong nhóm cách có tên là 夾 (火鈴夾命), không phải "
                       "同宮.",
                       "〈續星曜雜談〉", ps.SUPPORT_NONE, False),
        ),
        classification=ps.CLASS_UNRESOLVED,
        recommended_action=(
            "Không tìm thấy tên cách cho 'đồng cung'. Nguồn lại có cách 'giáp' cùng cặp sao — "
            "engine đang có cả hai; cần review xem cái nào là cách có tên."),
        product_decision=("Không Kiếp / Hỏa Linh đồng cung: là 'cách cục' hay chỉ là trạng thái "
                          "mô tả?"),
    ),
    ps.PatternDefinitionAudit(
        pattern_id="MA_DAU_DOI_KIEM",
        sourced=ps.SourcedDefinition(
            pattern_id="MA_DAU_DOI_KIEM",
            required_stars=_stars("MA_DAU_DOI_KIEM"),
            geometry=pt.GEOM_FIXED_BRANCH,
            positional_conditions=("Kình Dương tại Ngọ",),
            named_forms=("馬頭帶劍 (擎羊居午)",
                         "馬頭帶劍 — Mệnh tại Ngọ, Kình độc thủ, vô chính diệu (Trung Châu)",
                         "Mã đầu đới kiếm — Mệnh HOẶC Quan Lộc tại Ngọ, Kình tọa thủ, Hình–Mã hội "
                         "chiếu (Vân Đằng)"),
            evidence_ids=("EV_MDDK_1", "EV_MDDK_2", "EV_MDDK_3", "EV_MDDK_4"),
            note="Ba trường phái đồng ý ở lõi (Kình tại Ngọ) và khác nhau ở mọi thứ còn lại.",
        ),
        evidence=(
            _primary("EV_MDDK_1", "MA_DAU_DOI_KIEM",
                     "「馬頭帶劍，鎮衛邊疆。」 / 「馬頭帶劍，非夭折則主刑傷。」 — hai câu phú KHÔNG "
                     "nói sao nào, cung nào.",
                     "卷一《太微賦》《斗數骨髓賦》", ps.SUPPORT_PARTIAL, False, "", _URL_ZWDS1),
            _primary("EV_MDDK_2", "MA_DAU_DOI_KIEM",
                     "「擎羊子午卯酉……午凶……馬頭帶劍。」 — chú giải xếp tên cách dưới mục 擎羊 và "
                     "cho Ngọ vị trí riêng.",
                     "卷三〈擎羊〉", ps.SUPPORT_DIRECT, True),
            _zhongzhou("EV_MDDK_3", "MA_DAU_DOI_KIEM",
                       "「馬頭帶劍——即擎羊於午宮守命。」 chính cách: MỆNH tại Ngọ, Kình độc thủ, "
                       "KHÔNG có chính tinh đồng độ; hai biến thể khác thêm Tham Lang hoặc Thiên "
                       "Đồng.",
                       "《格局論 5-5》〈馬頭帶劍人橫勇〉", ps.SUPPORT_DIRECT, True),
            _van_dang("EV_MDDK_4", "MA_DAU_DOI_KIEM",
                      "“Cung Mệnh hay Quan Lộc an tại Ngọ, có Kình tọa thủ, có Hình, Mã hợp chiếu.” "
                      "— là nguồn sách duy nhất tìm được có đòi THIÊN MÃ.",
                      "§19.2.19 (bản scan)", ps.SUPPORT_DIRECT, True),
        ),
        conflict_note=(
            "Ba định nghĩa khác nhau ở cùng một cái tên: 全書 chỉ neo Kình tại Ngọ; Trung Châu đòi "
            "MỆNH tại Ngọ + Kình độc thủ + vô chính diệu; Vân Đằng đòi Mệnh HOẶC Quan Lộc tại Ngọ + "
            "Hình, Mã hội chiếu. Engine hiện chỉ đòi Kình cư Ngọ ở bất kỳ cung nào — tức là bản "
            "rộng nhất trong cả ba. Không chọn thay người duyệt."),
        school_interaction=(
            "Chọn định nghĩa nào là chọn trường phái nào; app đang trộn nguồn Việt (độ sáng) với "
            "tứ hóa Trung Châu, nên không có mặc định hiển nhiên."),
        recommended_action=(
            "Đưa ra review: giữ bản rộng, hay khóa theo một trường phái. KHÔNG tự chọn trong S2."),
        product_decision=("Mã đầu đới kiếm: chọn trường phái cho định nghĩa (全書 / Trung Châu / "
                          "Vân Đằng)"),
    ),
]


# --- The six flank patterns -----------------------------------------------------------------------

_FLANK_SOURCES = (
    ("GIAP_KINH_DA", "EV_GKD", "羊陀夾", "卷三〈擎羊〉",
     "「羊陀夾忌為敗局。」 ví dụ: 命 tại Thân, 擎羊 tại Dậu, 陀羅 tại Mùi, và HÓA KỴ ở cung bị giáp. "
     "Cách có tên trong chính văn là 羊陀夾**忌**, không phải 羊陀夾命 nói chung.",
     "Chính văn đòi thêm HÓA KỴ ở cung đích — engine không đòi, và cũng không thể đòi ở Phase 3A vì "
     "tứ hóa bị chặn khỏi phán định tồn tại. Đây là mâu thuẫn kiến trúc cần review, không phải một "
     "tham số cần thêm."),
    ("GIAP_KHONG_KIEP", "EV_GKK", "空劫夾命", "卷三〈劫空〉",
     "「劫空夾命為敗局。」 — cách có tên, cung đích là MỆNH.",
     "Ví dụ trong bản chuyển tự bị hỏng (命 tại Hợi, 劫 tại Tý, 空 cũng tại Hợi — không thể giáp "
     "được); cung liền kề còn lại phải là Tuất. Đây là một trong hai chỗ lỗi chuyển tự đã thấy, và "
     "là lý do cụ thể phải đối chiếu bản in."),
    ("GIAP_HOA_LINH", "EV_GHL", "火鈴夾命", "卷三〈火星〉",
     "「火鈴夾命為敗局。」 ví dụ: 命 tại Dần, 火 tại Sửu, 鈴 tại Mão — hai cung liền kề.",
     "Vương Đình Chi xác nhận nhóm ba cặp sát tinh giáp cung (羊陀夾, 空劫夾, 火鈴夾) và coi 火鈴夾命 "
     "là cách có tên."),
    ("GIAP_TA_HUU", "EV_GTH", "左右夾命", "卷三〈左輔右弼〉",
     "「左右夾命為貴格」 ví dụ: 命 tại Sửu, 左輔 tại Tý, 右弼 tại Dần.",
     "Không đồng nghĩa với 左右同宮 hay 左右三方."),
    ("GIAP_XUONG_KHUC", "EV_GXK", "昌曲夾命", "卷三〈文昌文曲〉",
     "「昌曲夾命最為奇」 ví dụ: 命 tại Sửu, 文昌 tại Dần, 文曲 tại Tý.",
     "Vương Đình Chi công nhận hình học nhưng cho rằng lực của 相夾 yếu hơn đồng cung / xung chiếu / "
     "tam hợp — một bất đồng về TRỌNG SỐ, thuộc định phẩm, không thuộc S2."),
    ("GIAP_KHOI_VIET", "EV_GKV", "魁鉞夾命", "卷三〈魁鉞〉",
     "「魁鉞夾命為奇格」 ví dụ: 命 tại Thìn, 天魁 tại Mão, 天鉞 tại Tỵ.",
     "Trung Châu dạy bản chặt hơn (貴星夾命): ngoài Khôi–Việt giáp Mệnh còn đòi 恩光、天貴 tọa thủ "
     "Mệnh — hai sao app không hề an. Ghi làm SCHOOL_INTERACTION."),
)

for _pid, _ev, _name, _section, _proposition, _note in _FLANK_SOURCES:
    AUDITS.append(ps.PatternDefinitionAudit(
        pattern_id=_pid,
        sourced=ps.SourcedDefinition(
            pattern_id=_pid,
            required_stars=_stars(_pid),
            geometry=pt.GEOM_FLANK,
            positional_conditions=(_MENH_ANCHOR,),
            named_forms=(_name,),
            evidence_ids=(f"{_ev}_1",),
            note=("Hình học 'giáp' của chính văn KHỚP engine: đúng hai cung liền kề hai bên cung "
                  "đích. Khác biệt nằm ở CUNG ĐÍCH — cách có tên trong chính văn là giáp **Mệnh**, "
                  "engine phát hiện mọi cung bị giáp."),
        ),
        evidence=(
            _primary(f"{_ev}_1", _pid, _proposition, _section, ps.SUPPORT_DIRECT, True, _note),
        ),
        recommended_action=(
            "Review: cách có tên đòi cung đích là Mệnh; engine không đòi. Đây là khác biệt về phạm "
            "vi, không phải về hình học giáp — canonical flank resolver vẫn đúng."),
    ))

AUDITS.append(ps.PatternDefinitionAudit(
    pattern_id="VO_CHINH_DIEU",
    sourced=ps.SourcedDefinition(
        pattern_id="VO_CHINH_DIEU",
        geometry=pt.GEOM_PALACE_STATE,
        positional_conditions=("cách có tên trong chính văn là 命無正曜 — nói về cung MỆNH",),
        named_forms=("命無正曜",),
        evidence_ids=("EV_VCD_1", "EV_VCD_2", "EV_VCD_3"),
        note=("Câu hỏi phân loại có câu trả lời phân kỳ: chính văn xử lý như TRẠNG THÁI của cung "
              "Mệnh (kết quả tùy Tài/Quan và tam phương), Trung Châu gọi thẳng là một 格. Mượn sao "
              "đối cung là thủ tục LUẬN GIẢI, không phải điều kiện hình thành — điều này thì cả ba "
              "nguồn thống nhất, và trùng với mặc định hiện tại của engine."),
    ),
    evidence=(
        _primary("EV_VCD_1", "VO_CHINH_DIEU",
                 "「命無正曜，夭折孤貧。」 — câu phú nói về cung MỆNH không có chính diệu.",
                 "卷一《斗數骨髓賦》", ps.SUPPORT_DIRECT, True, "", _URL_ZWDS1),
        _primary("EV_VCD_2", "VO_CHINH_DIEU",
                 "「若命宮無正曜者，財官二宮有吉星拱照……」 — xử lý như một trạng thái của cung Mệnh "
                 "mà kết quả phụ thuộc Tài/Quan và tam phương.",
                 "卷三", ps.SUPPORT_DIRECT, True),
        _zhongzhou("EV_VCD_3", "VO_CHINH_DIEU",
                   "「命無正曜——即命宮無正曜坐守。」 gọi thẳng là một cách; và 「例應借用對宮的星曜來"
                   "推斷」 — mượn sao đối cung để LUẬN, không phải để thành cách.",
                   "《格局論 5-5》〈命無正曜僅合古人〉", ps.SUPPORT_DIRECT, True),
    ),
    classification=ps.CLASS_UNRESOLVED,
    recommended_action=(
        "Cần quyết định phân loại: PALACE_STATE hay PATTERN_DEFINITION. Nguồn có tên gọi chỉ cho "
        "cung MỆNH; engine đánh dấu mọi cung vô chính diệu. S2 chỉ báo cáo."),
    product_decision=("Vô chính diệu: PALACE_STATE hay PATTERN_DEFINITION, và có giới hạn ở cung "
                      "Mệnh không"),
))


# --- Group B: the four with no locked definition --------------------------------------------------

AUDITS += [
    ps.PatternDefinitionAudit(
        pattern_id="CU_NHAT",
        sourced=ps.SourcedDefinition(
            pattern_id="CU_NHAT",
            required_stars=_stars("CU_NHAT"),
            geometry=pt.GEOM_SAME_PALACE,
            positional_conditions=("Mệnh tại Dần hoặc Thân (chính văn); chỉ Dần (Trung Châu)",),
            named_forms=("巨日同宮", "巨日寅宮立命", "巨日申宮立命",
                         "巨日拱照 (tam hợp / xung chiếu)"),
            evidence_ids=("EV_CN_1", "EV_CN_2", "EV_CN_3"),
            note=("Định nghĩa CÓ tồn tại và có hình học rõ — nhưng 'Cự Nhật' là tên họ, không phải "
                  "một vị từ. Ít nhất hai cấu trúc khác nhau mang tên này: đồng cung tại Dần/Thân, "
                  "và 拱照 (vd Thái Dương Ngọ, Cự Môn Tuất)."),
        ),
        evidence=(
            _primary("EV_CN_1", "CU_NHAT",
                     "「巨日同宮官封三代。」 — đòi ĐỒNG CUNG, không nói địa chi.",
                     "卷一《斗數骨髓賦》", ps.SUPPORT_PARTIAL, True, "", _URL_ZWDS1),
            _primary("EV_CN_2", "CU_NHAT",
                     "「巨日寅宮立命」 / 「巨日命立申宮亦妙」 / 「巨日拱照亦為奇，假如日午宮巨在戌"
                     "宮」 — chính văn công nhận cả bản đồng cung tại Dần/Thân LẪN bản tam hợp.",
                     "卷三〈巨門〉", ps.SUPPORT_DIRECT, True),
            _zhongzhou("EV_CN_3", "CU_NHAT",
                       "巨日同宮格 chính danh là ĐỒNG CUNG với Mệnh tại DẦN; Thân không đạt vì Thái "
                       "Dương đã suy. Bản tam hợp/xung chiếu được xếp riêng dưới 巨日拱照對三合.",
                       "《格局論 5-4》〈巨日同宮利口才〉", ps.SUPPORT_DIRECT, True),
        ),
        conflict_note=(
            "Xung đột hai tầng. (1) Giữa các nguồn: chính văn cho cả Dần và Thân, Trung Châu chỉ "
            "nhận Dần. (2) Trong chính app: hai detector cũ dùng hình học khác nhau cho cùng cái "
            "tên — tuvi._CACH_CUC dò trên tam hợp của MỆNH, tuvi._CHINH_TINH_FAMILIES dò trên CẢ "
            "BÀN. Cả hai đều không có điều kiện Dần/Thân mà chính văn đòi."),
        proposed_definition=(
            "ĐỀ XUẤT, CHƯA IMPLEMENT: tách thành hai định nghĩa riêng — CU_NHAT_DONG_CUNG (Cự Môn + "
            "Thái Dương đồng cung, Mệnh tại Dần/Thân) và CU_NHAT_CUNG_CHIEU (bản tam hợp/xung "
            "chiếu). Không gộp."),
        recommended_action=(
            "Không giải quyết bằng cách chọn một implementation. Cần bản in để chốt Dần/Thân, và "
            "một quyết định sản phẩm về việc có tách hai cách hay không."),
        product_decision="Cự Nhật: chốt Dần/Thân theo ấn bản nào, và tách 同宮 với 拱照 hay không",
    ),
    ps.PatternDefinitionAudit(
        pattern_id="NHAT_NGUYET",
        sourced=ps.SourcedDefinition(
            pattern_id="NHAT_NGUYET",
            named_forms=("日月同臨", "日月同宮", "日月並明", "日月會明", "日月照壁", "明珠出海",
                         "日月反背"),
            evidence_ids=("EV_NN_1", "EV_NN_2", "EV_NN_3", "EV_NN_4"),
            note=("Kết quả quan trọng nhất của mục này là một câu phủ định: 'Nhật Nguyệt' KHÔNG "
                  "phải một cách. Đó là tên họ của ít nhất bảy cấu trúc có tên riêng, hình học "
                  "khác nhau, và một số mâu thuẫn nhau. Gộp chúng thành một vị từ là sai ngay từ "
                  "định danh, nên S2 không đề xuất bất kỳ hình học nào cho NHAT_NGUYET."),
        ),
        evidence=(
            _primary("EV_NN_1", "NHAT_NGUYET",
                     "「日月同臨官居侯伯」 và 「日月並明佐九重於堯殿」 — hai cách có tên khác nhau, "
                     "và câu phú KHÔNG kèm hình học nào.",
                     "卷一《斗數骨髓賦》", ps.SUPPORT_PARTIAL, False, "", _URL_ZWDS1),
            _primary("EV_NN_2", "NHAT_NGUYET",
                     "「日月同未命安丑侯伯之材」 — Nhật Nguyệt đồng cung tại MÙI trong khi MỆNH ở "
                     "SỬU (xung chiếu). Đây KHÔNG phải 'Nhật Nguyệt tọa thủ Mệnh'.",
                     "卷三", ps.SUPPORT_DIRECT, True,
                     "Đúng loại phân biệt mà một vị từ gộp sẽ xóa mất."),
            _primary("EV_NN_3", "NHAT_NGUYET",
                     "「若反背日戌月辰，子月午……勿概以反背論」 — 日月反背 có hai bộ vị trí cụ thể, "
                     "kèm cảnh báo không được dán nhãn bừa.",
                     "卷三〈太陽太陰拱照〉", ps.SUPPORT_DIRECT, True),
            _van_dang("EV_NN_4", "NHAT_NGUYET",
                      "§19.1.5 định nghĩa Nhật Nguyệt chiếu bích: cung đích (Mệnh/Điền/Tài) tại Sửu "
                      "với Nhật–Nguyệt đồng cung tại Mùi xung chiếu, hoặc ngược lại; §19.2.14 "
                      "(Nhật Nguyệt đồng lâm) có OCR mâu thuẫn hình học, phải đối chiếu ảnh trang.",
                      "§19.1.5, §19.2.14 (bản scan)", ps.SUPPORT_PARTIAL, True,
                      "OCR của §19.2.14 tự mâu thuẫn — ghi lại đúng như vậy, không đoán."),
        ),
        recommended_action=(
            "Không định nghĩa NHAT_NGUYET như một cách. Nếu cần, khai từng cách có tên riêng, mỗi "
            "cách một PatternDefinition với hình học của chính nó."),
        product_decision=("Nhật Nguyệt: chọn những cách có tên nào được đưa vào registry (mỗi cách "
                          "một định nghĩa)"),
    ),
    ps.PatternDefinitionAudit(
        pattern_id="PHU_TUONG",
        sourced=ps.SourcedDefinition(
            pattern_id="PHU_TUONG",
            required_stars=_stars("PHU_TUONG"),
            named_forms=("府相朝垣",),
            evidence_ids=("EV_PT_1", "EV_PT_2", "EV_PT_3", "EV_PT_4"),
            note=("'Phủ Tướng' trần trụi không phải một cách có tên: chính văn gọi hai sao là "
                  "'thần của áo cơm'. Cách có tên là 府相朝垣, và ba nguồn cho ba hình học khác "
                  "nhau. Dùng tên rút gọn sẽ gộp mất đúng chỗ doctrine phân biệt."),
        ),
        evidence=(
            _primary("EV_PT_1", "PHU_TUONG",
                     "「天府天相乃為衣祿之神。」 — mô tả chức năng của cặp sao, không phải một cách "
                     "có tên.",
                     "卷一《斗數骨髓賦》", ps.SUPPORT_NONE, False, "", _URL_ZWDS1),
            _primary("EV_PT_2", "PHU_TUONG",
                     "「府相同來會命宮。」 — đòi cả hai HỘI về cung MỆNH; không nói đồng cung.",
                     "卷一《斗數骨髓賦》", ps.SUPPORT_PARTIAL, True, "", _URL_ZWDS1),
            _primary("EV_PT_3", "PHU_TUONG",
                     "「府相朝垣千鍾食祿，命寅申，府相在財帛宮，祿官朝者……」 — đòi Mệnh tại Dần/"
                     "Thân và thế 'triều' của Tài/Quan.",
                     "卷三", ps.SUPPORT_DIRECT, True,
                     "Chữ 「府相在財帛宮」 khả nghi: hai sao nói chung không thể cùng ở một cung Tài "
                     "Bạch. Nghi là bản chuyển tự bị nén/hỏng — phải đối chiếu bản in."),
            _zhongzhou("EV_PT_4", "PHU_TUONG",
                       "「府相朝垣格——即天府、天相二星，會照命宮。」 ví dụ: Mệnh tại Ngọ, Thiên Phủ "
                       "tại Tuất, Thiên Tướng tại Dần — cùng tam hợp Dần–Ngọ–Tuất.",
                       "《格局論 5-1》〈府相朝垣重天相〉", ps.SUPPORT_DIRECT, True),
        ),
        conflict_note=(
            "Ba hình học cho cùng một tên: chính văn đòi Mệnh tại Dần/Thân + thế triều của Tài/Quan "
            "(và câu chữ khả nghi); Trung Châu đòi Phủ và Tướng hội chiếu Mệnh qua tam hợp; Vân "
            "Đằng cho cung đích là Mệnh HOẶC Quan Lộc với một sao tọa thủ và sao kia chiếu. Không "
            "tự chọn."),
        proposed_definition=(
            "ĐỀ XUẤT, CHƯA IMPLEMENT: nếu đưa vào registry thì phải là PHU_TUONG_TRIEU_VIEN với một "
            "trường phái được khai rõ, không phải PHU_TUONG chung chung."),
        recommended_action="Cần bản in để giải chỗ khả nghi ở 卷三, rồi mới quyết định trường phái.",
        product_decision="Phủ Tướng: chọn trường phái cho 府相朝垣, và bỏ tên rút gọn 'Phủ Tướng'",
    ),
    ps.PatternDefinitionAudit(
        pattern_id="LOC_QUYEN_KHOA",
        sourced=ps.SourcedDefinition(
            pattern_id="LOC_QUYEN_KHOA",
            positional_conditions=("hội về cung Mệnh (chính văn, Trung Châu); Mệnh HOẶC Quan Lộc "
                                   "(Vân Đằng)",),
            named_forms=("科權祿拱", "科權祿合", "三奇加會 / 三奇嘉會", "Khoa Quyền Lộc củng"),
            evidence_ids=("EV_LQK_1", "EV_LQK_2", "EV_LQK_3", "EV_LQK_4"),
            note=("Điểm chung của mọi nguồn, và là điều quan trọng nhất: cách này neo vào MỘT CUNG "
                  "ĐÍCH. 'Ba hóa có mặt đâu đó trên bàn' không phải cách — đúng như ghi chú hiện "
                  "có trong registry. Khác biệt nằm ở cung đích và ở chỗ phải tọa thủ hay chỉ cần "
                  "hội."),
        ),
        evidence=(
            _primary("EV_LQK_1", "LOC_QUYEN_KHOA",
                     "「科權祿拱，定為扳桂之高人。」 / 「科權祿合富貴雙全。」 — ba hóa 'củng/hợp', "
                     "không liệt kê cung nào.",
                     "卷一《斗數骨髓賦》", ps.SUPPORT_PARTIAL, False, "", _URL_ZWDS1),
            _primary("EV_LQK_2", "LOC_QUYEN_KHOA",
                     "「在命宮極佳，三方次吉。」 — ở MỆNH là tốt nhất, tam phương là thứ; tức là có "
                     "cung đích, và không đòi ba hóa nằm ba cung khác nhau.",
                     "卷三〈科權祿〉", ps.SUPPORT_DIRECT, True),
            _zhongzhou("EV_LQK_3", "LOC_QUYEN_KHOA",
                       "「三奇加會格——即化祿、化權、化科三曜會合命宮。」 bản ưa dùng: Hóa Lộc TỌA "
                       "THỦ Mệnh, Quyền và Khoa hội về từ tam phương.",
                       "《格局論 5-1》〈三奇格取難純美〉", ps.SUPPORT_DIRECT, True),
            _van_dang("EV_LQK_4", "LOC_QUYEN_KHOA",
                      "“Cung Mệnh hay Quan Lộc có Khoa, Quyền, Lộc hội chiếu.” — cung đích có thể "
                      "là Quan Lộc, và chỉ cần hội chiếu.",
                      "§19.2.23 (bản scan)", ps.SUPPORT_DIRECT, True),
        ),
        conflict_note=(
            "Cùng đòi một cung đích nhưng khác nhau ở: cung đích là gì (Mệnh, hay Mệnh/Quan Lộc), "
            "và có bắt buộc một hóa TỌA THỦ hay không. Ba nguồn, ba đáp án."),
        school_interaction=(
            "SCHOOL_INTERACTION_REQUIRED: hình học không đổi theo trường phái, nhưng SAO NÀO MANG "
            "HÓA thì có. Bảng tứ hóa của 全書 卷二 cho can Canh là 太陽祿·武曲權·太陰科·天同忌, "
            "trong khi app dùng bảng Trung Châu (Vương Đình Chi) với Canh Khoa Thiên Phủ. Cùng một "
            "định nghĩa hình học sẽ khớp những lá số KHÁC NHAU tùy bảng nào đang chạy."),
        proposed_definition=(
            "ĐỀ XUẤT, CHƯA IMPLEMENT: LOC_QUYEN_KHOA phải khai cung đích + phân biệt tọa thủ/hội "
            "chiếu + khai rõ bảng tứ hóa mà định nghĩa dựa vào."),
        recommended_action=(
            "Quyết định trường phái trước, vì nó quyết định cả cung đích lẫn bảng tứ hóa. Không tự "
            "hòa lẫn."),
        product_decision=("Lộc–Quyền–Khoa: chốt trường phái định nghĩa và cách nó tương tác với "
                          "bảng tứ hóa Trung Châu"),
    ),
]


# --- Editions -------------------------------------------------------------------------------------

EDITIONS: list[ps.EditionCandidate] = [
    ps.EditionCandidate(
        candidate_id="ZWDS_XINYITANG_2017_FACSIMILE",
        work="紫微斗數全書（明末清初木刻真本）【原彩色本】",
        author="【宋】陳希夷撰、【明】潘希尹補輯 (thác danh)",
        publisher="心一堂 (phát hành 秀威)",
        year="2017-03-01",
        edition="Bản facsimile màu theo mộc bản 文光堂 cuối Minh – đầu Thanh",
        provenance_quality="Có tên sách, nhà xuất bản, ngày, số trang và ISBN 9789888266944",
        completeness="266 trang, ba quyển",
        scan_quality="Bản in facsimile màu; không tìm thấy bản scan tự do",
        stable_pagination="Có — một ấn bản in xác định, trích được theo trang",
        availability_for_audit="Mua được; chưa có bản chụp trang tiêu đề trong tay",
        known_reprint_variation=(
            "Nhà xuất bản nêu rõ bản in thạch bản thời Dân Quốc (bản được tái bản nhiều nhất) sai "
            "lệch nhiều so với mộc bản — ví dụ 太陰居丑 thay vì 太陰居子, 帝皇局 thay vì 帝星局, và "
            "sai ở bảng tứ hóa. Đây chính là loại sai một audit provenance phải chặn."),
        recommendation=ps.EDITION_RECOMMENDED,
        evidence_tier=ps.TIER_SECONDARY,
        note=("Ứng viên khóa trang mạnh nhất tìm được cho CHÍNH VĂN. Đề xuất kỹ thuật, không phải "
              "quyết định sản phẩm: chốt ấn bản canonical cho ruleset là việc của người duyệt."),
        urls=("https://www.ncc.com.tw/books/goods.php?id=14701",
              "https://store.showwe.tw/books.aspx?b=112370"),
    ),
    ps.EditionCandidate(
        candidate_id="ZWDS_WIKISOURCE_TRANSCRIPTION",
        work="紫微斗數全書 — bản chuyển tự Wikisource (卷一/卷二/卷三)",
        author="—",
        publisher="Wikisource",
        year="—",
        edition="Không có: không khai ấn bản nguồn",
        provenance_quality="Tra cứu được và có tên thiên/quyển, nhưng không truy về một bản in nào",
        completeness="Đủ ba quyển",
        scan_quality="Văn bản, không phải ảnh trang",
        stable_pagination="Không — không có số trang",
        availability_for_audit="Tự do, tức thời",
        known_reprint_variation=(
            "Có lỗi chuyển tự thấy rõ: ví dụ 空劫夾命 (命 tại Hợi, 劫 tại Tý, 空 cũng tại Hợi — "
            "không giáp được) và 府相朝垣 (「府相在財帛宮」). Đợt audit này gặp cả hai."),
        recommendation=ps.EDITION_NOT_RECOMMENDED,
        evidence_tier=ps.TIER_PRIMARY,
        note=("Là nhân chứng làm việc của toàn bộ trích dẫn 全書 trong đợt này, và chính vì thế "
              "không có mệnh đề nào ở đây được VERIFIED. Trích theo TÊN THIÊN vẫn có giá trị: tên "
              "thiên sống sót qua mọi lần đổi trang."),
        urls=(_URL_ZWDS1, _URL_ZWDS2, _URL_ZWDS3),
    ),
    ps.EditionCandidate(
        candidate_id="VDTTL_IA_1957_SCAN",
        work="Tử Vi Đẩu Số Tân Biên",
        author="Vân Đằng Thái Thứ Lang",
        publisher="Không khóa được (một mô tả gán cho Tín Đức Thư Xã, Sài Gòn — chưa kiểm chứng)",
        year="Giấy phép in đọc được trong bản scan là 13-5-57",
        edition="Không khai số lần in",
        provenance_quality=("Bản scan có thật, số trang in nhìn thấy được; metadata người tải lên "
                            "không rõ"),
        completeness="Có số trang in tới ít nhất tr. 271; tổng số thường được gán là 277",
        scan_quality="Ảnh trang dùng được; OCR kém, sai dấu nhiều (Đẩu, quyền, hồng…)",
        stable_pagination="Chỉ ổn định TRONG chính bản scan đó",
        availability_for_audit="Tự do trên Internet Archive",
        known_reprint_variation=(
            "Cùng nhan đề lưu hành ở các dạng 277 / 358 / 360 / 427 trang — số trang KHÔNG chuyển "
            "được giữa các bản."),
        recommendation=ps.EDITION_ACCEPTABLE,
        evidence_tier=ps.TIER_TERTIARY,
        note=("Trích được nếu đóng băng đúng file/checksum và gọi đúng tên: 'bản scan IA có giấy "
              "phép 1957', KHÔNG phải 'ấn bản 1956'."),
        urls=(_URL_VDTTL, "https://archive.org/metadata/TuViDdauSoTanBien-VDThaiThuLang-DV"),
    ),
    ps.EditionCandidate(
        candidate_id="VDTTL_THOIDAI_2012",
        work="Tử Vi Đẩu Số Tân Biên",
        author="Vân Đằng Thái Thứ Lang",
        publisher="NXB Thời Đại",
        year="2012",
        edition="Bản sắp chữ lại, 427 trang",
        provenance_quality="Danh mục thương mại; chưa xem trang bản quyền",
        completeness="427 trang",
        scan_quality="Không có bản scan đầy đủ đáng tin",
        stable_pagination="Có, trong chính ấn bản này — nhưng đã sắp lại so với bản 277 trang",
        availability_for_audit="Mua được",
        known_reprint_variation="Khác hẳn các bản 277/358/360 trang",
        recommendation=ps.EDITION_ACCEPTABLE,
        evidence_tier=ps.TIER_SECONDARY,
        note="Khóa trang được sau khi chụp trang tiêu đề và trang bản quyền.",
        urls=("https://www.fahasa.com/tu-vi-da-u-so-tan-bien.html",),
    ),
    ps.EditionCandidate(
        candidate_id="VDTTL_REPRODUCTIONS_358_360",
        work="Tử Vi Đẩu Số Tân Biên — các bản chụp lại 358 / 360 trang",
        author="Vân Đằng Thái Thứ Lang (ghi trên bìa)",
        publisher="Không khai",
        year="Không khai",
        edition="Không xác định",
        provenance_quality="Không có colophon; rao bán như 'bản cổ'",
        completeness="358 hoặc 360 trang",
        scan_quality="Bản photocopy",
        stable_pagination="Không xác định được là ấn bản nào",
        availability_for_audit="Mua được nhưng không định danh được",
        known_reprint_variation="Chính chúng là bằng chứng của việc sắp lại trang",
        recommendation=ps.EDITION_NOT_RECOMMENDED,
        evidence_tier=ps.TIER_TERTIARY,
        note="Không định danh được thì không khóa nguồn được, dù cầm sách trên tay.",
    ),
    ps.EditionCandidate(
        candidate_id="ZWDS_YULIN_2020",
        work="紫微斗數全書（重新斷義）",
        author="陳希夷 nguyên tác; 曾正興 ngắt câu/diễn giải lại",
        publisher="育林出版社 (Đài Loan)",
        year="2020-11",
        edition="Bản sắp chữ lại kèm chú giải; ISBN 9789866677717",
        provenance_quality="Có danh mục nhà xuất bản",
        completeness="Nguồn bán báo 426 trang, nguồn khác báo 432 — phải kiểm bản in",
        scan_quality="Không có bản scan",
        stable_pagination="Có trong chính nó; không tương thích với facsimile",
        availability_for_audit="Mua được",
        known_reprint_variation="Là bản diễn giải lại, không phải facsimile",
        recommendation=ps.EDITION_ACCEPTABLE,
        evidence_tier=ps.TIER_SECONDARY,
        note=("Dùng được nếu trích kèm ISBN và bản cụ thể; không thay được facsimile khi cần chính "
              "văn."),
        urls=("https://www.books.com.tw/products/0010876954",),
    ),
    ps.EditionCandidate(
        candidate_id="ZWDS_IA_NANBEISHANREN",
        work="紫微斗數全書（明版今注）/ 紫微斗數全書 — bản người dùng tải lên IA",
        author="南北山人",
        publisher="Không có metadata",
        year="Không có",
        edition="Không xác định",
        provenance_quality="Không có nhà xuất bản, không có năm; OCR Tesseract, 72 ppi",
        completeness="219 và 225 tờ scan ở hai bản khác nhau",
        scan_quality="Thấp",
        stable_pagination="Không — hai bản đã khác số tờ nhau",
        availability_for_audit="Tự do",
        known_reprint_variation="Hai bản PDF lưu hành không trùng số tờ, tự chúng chứng minh điều đó",
        recommendation=ps.EDITION_NOT_RECOMMENDED,
        evidence_tier=ps.TIER_TERTIARY,
        note="Bản đọc tạm; không khóa nguồn được.",
        urls=("https://archive.org/metadata/20210923_20210923_0241",),
    ),
    ps.EditionCandidate(
        candidate_id="THIEN_LUONG_TVNL_TOANTHU_2013",
        work="Tử Vi Nghiệm Lý Toàn Thư",
        author="Thiên Lương (Lê Quang Khải)",
        publisher="NXB Thời Đại",
        year="2013",
        edition="Bản sắp chữ lại, 358 trang",
        provenance_quality=("Nhiều danh mục thương mại khớp nhau về nhan đề, năm, nhà xuất bản, số "
                            "trang"),
        completeness="358 trang",
        scan_quality="Có bản scan IA của bản hải ngoại 1985 (300 ppi), khác ấn bản này",
        stable_pagination="Có trong chính nó; KHÔNG chuyển được sang bản scan 1985",
        availability_for_audit="Mua được",
        known_reprint_variation="Bản 1974 (240 trang) là tác phẩm khác, không phải bản in lại",
        recommendation=ps.EDITION_ACCEPTABLE,
        evidence_tier=ps.TIER_SECONDARY,
        note="Nhân chứng Việt Nam thứ hai, hữu ích để đối chiếu chéo dòng Vân Đằng.",
        urls=("https://archive.org/metadata/TViNghihmLToanThu-dv",),
    ),
    ps.EditionCandidate(
        candidate_id="NGUYEN_PHAT_LOC_TU_VI_HAM_SO_1970",
        work="Tử Vi Hàm Số",
        author="Nguyễn Phát Lộc",
        publisher="Tủ sách Khoa Học Nhân Văn (Sài Gòn)",
        year="1970",
        edition="Không khai số lần in; 462 trang",
        provenance_quality="Mô tả của người bán sách cũ về một bản vật lý",
        completeness="462 trang",
        scan_quality="Không tìm thấy bản scan đầy đủ",
        stable_pagination="Bản 2024 (NXB Hồng Đức) đã sắp lại thành 496 trang",
        availability_for_audit="Khó",
        known_reprint_variation="462 → 496 trang",
        recommendation=ps.EDITION_ACCEPTABLE,
        evidence_tier=ps.TIER_TERTIARY,
        note=("Mục lục có phần 'Luận về Bản Mệnh, Cục, Cách' — đúng phạm vi PATTERN_DEFINITION, nên "
              "đáng lấy làm nhân chứng thứ ba nếu cần."),
    ),
    ps.EditionCandidate(
        candidate_id="ZWDS_QUANJI_18FEIXING_2012",
        work="十八飛星策天紫微斗數全集精鈔本",
        author="陳希夷 (thác danh); 黃家騁 biên hiệu",
        publisher="大元書局 (Đài Loan)",
        year="2012-03",
        edition="630 trang; ISBN 9789866171680",
        provenance_quality="Danh mục có mô tả chi tiết nội dung",
        completeness="Chính văn 6 quyển/434 trang + phụ lục",
        scan_quality="Không có bản scan mở",
        stable_pagination="Có trong chính nó",
        availability_for_audit="Mua được",
        known_reprint_variation="—",
        recommendation=ps.EDITION_NOT_RECOMMENDED,
        evidence_tier=ps.TIER_SECONDARY,
        note=("全集 KHÔNG phải 全書. Đây là hệ mười tám phi tinh trộn với tư liệu về sau; không "
              "được âm thầm thay cho 全書."),
        urls=("https://www.books.com.tw/products/0010538169",),
    ),
]


# --- School interactions --------------------------------------------------------------------------

INTERACTIONS: list[ps.SchoolInteraction] = [
    ps.SchoolInteraction(
        interaction_id="SI_TU_HOA_TABLE",
        pattern_id="LOC_QUYEN_KHOA",
        definition_school=SCHOOL_SANHE,
        app_layer="transformation_mapping_source (tứ hóa)",
        app_school=SCHOOL_ZHONGZHOU,
        detail=("Bảng tứ hóa của 全書 卷二 cho can Canh là 太陽祿·武曲權·太陰科·天同忌; app chạy "
                "bảng Trung Châu (Vương Đình Chi) với Canh Khoa Thiên Phủ. Định nghĩa cách lấy từ "
                "chính văn sẽ khớp những lá số khác với định nghĩa chạy trên bảng đang dùng — hình "
                "học giống nhau, sao mang hóa khác nhau."),
    ),
    ps.SchoolInteraction(
        interaction_id="SI_KHOI_VIET_EXTRA_STARS",
        pattern_id="GIAP_KHOI_VIET",
        definition_school=SCHOOL_ZHONGZHOU,
        app_layer="patterns.py — giáp cách",
        app_school="Chính văn 全書 (một câu, một ví dụ)",
        detail=("Trung Châu dạy bản chặt hơn: ngoài Khôi–Việt giáp Mệnh còn đòi 恩光、天貴 tọa thủ "
                "Mệnh. App không an hai sao đó, nên bản Trung Châu hiện KHÔNG thể thực hiện được — "
                "đó là một sự thật về phạm vi, không phải một lỗi."),
    ),
    ps.SchoolInteraction(
        interaction_id="SI_MDDK_TARGET",
        pattern_id="MA_DAU_DOI_KIEM",
        definition_school="全書 / Trung Châu / Vân Đằng — ba đáp án",
        app_layer="patterns.py — FIXED_BRANCH",
        app_school="Không khai",
        detail=("Engine chỉ đòi Kình Dương cư Ngọ, không đòi cung đích. Đó là hợp của cả ba trường "
                "phái chứ không phải một trường phái nào — nên hiện không truy về được nguồn nào."),
    ),
    ps.SchoolInteraction(
        interaction_id="SI_VCD_CLASSIFICATION",
        pattern_id="VO_CHINH_DIEU",
        definition_school="全書 (trạng thái cung) vs Trung Châu (một 格)",
        app_layer="patterns.py + palace_context.py",
        app_school="Không khai",
        detail=("Chính văn nói về cung MỆNH vô chính diệu như một trạng thái; Trung Châu gọi thẳng "
                "là cách. App đánh dấu MỌI cung vô chính diệu và xếp vào registry cách cục — tức "
                "là đang chọn nhánh Trung Châu rồi mở rộng nó, mà không khai ra."),
    ),
    ps.SchoolInteraction(
        interaction_id="SI_ENGINE_FORMALIZED",
        pattern_id="TU_PHU_VU_TUONG",
        definition_school="Không có — hình thức hóa từ tuvi._CACH_CUC",
        app_layer="patterns.py — nhóm chính tinh",
        app_school="Sản phẩm, không phải trường phái",
        detail=("Ba định nghĩa nhóm chính tinh (Tử Phủ Vũ Tướng, Sát Phá Tham, Cơ Nguyệt Đồng "
                "Lương) được hình thức hóa từ một detector cũ của app, rồi được gán nguồn AN SAO. "
                "Vậy authority thật của chúng là ENGINE_FORMALIZED — đúng như trường authority "
                "đang khai — và không có trường phái nào đứng sau."),
    ),
]

ps.register(AUDITS, EDITIONS, INTERACTIONS)
