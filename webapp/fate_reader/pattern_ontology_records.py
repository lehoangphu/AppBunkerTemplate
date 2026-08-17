"""The S2.5 design itself: one decision per concept, the V2 draft, and the questions for the owner.

Split from :mod:`fate_reader.pattern_ontology` for the same reason the S2 ledger was split from its
mechanism — a decision changes when doctrine or a book says so, and the categories should not have
to be touched when it does.

Read the decisions in the order they were actually reached, because the order is the argument:

1. **Sát Phá Tham is not a cách.** Vương Đình Chi states the three stars *always* meet in tam hợp,
   by the construction of the star system. A detector for "these three in a trine" therefore fires
   on every chart ever cast. It is not weakly sourced — it carries no information at all, and no
   amount of page-locking would have revealed that, because the defect is in the *category*.
2. Once that is admitted, **Tử Phủ Vũ Tướng** falls out the same way: no ``紫府武相`` compound exists
   in the 全書, and the one source that names the group defines "hội hợp" as đồng cung *or* mutual
   chiếu — which is a family, not a geometry.
3. And then the pattern in the mismatches becomes legible. **The classical named forms name a target
   palace.** 機月同梁 wants Mệnh at Dần/Thân. All six giáp cách are 夾**命**. 命無正曜 is about Mệnh.
   The engine anchors none of them. That is one systematic defect wearing ten faces, not ten defects.

So this file proposes: two star families retired from the pattern engine, two conjunctions demoted
to descriptive configurations, six flank patterns split into a named Mệnh-anchored form plus the
descriptive any-palace geometry the engine currently computes, vô chính diệu split into a palace
state and a named ``MENH_VO_CHINH_DIEU``, and the four unlocked names either split into their real
variants or declared families.

**Nothing is implemented.** Every entry is a draft with a decision status, and eight questions go to
the owner with a recommendation attached — because "product decision required" without a
recommendation is just the work handed back.
"""

from __future__ import annotations

from . import pattern_ontology as po, pattern_sources as ps, patterns as pt

_ZWDS = "PATTERN_DEFINITION_ZWDS_QUANSHU_v1"
_VDTTL = "PATTERN_DEFINITION_VDTTL_TVDSTB_v1"
_ZHONGZHOU = "PATTERN_DEFINITION_ZHONGZHOU_v1"

_S_CLASSICAL = po.VARIANT_SCHOOLS[po.VARIANT_CLASSICAL]
_S_VN = po.VARIANT_SCHOOLS[po.VARIANT_VIETNAMESE]
_S_ZZ = po.VARIANT_SCHOOLS[po.VARIANT_ZHONGZHOU]

#: Branch indices used by the proposals. Tý=0 … Hợi=11, matching ``synthesis.BRANCH_CODES``.
DAN, NGO, THAN = 2, 6, 8


def _stars(pattern_id: str) -> tuple[str, ...]:
    return pt.DEFINITIONS[pattern_id].required_stars


# --- 1. What each existing concept actually is ----------------------------------------------------

DECISIONS: list[po.ConceptDecision] = [
    po.ConceptDecision(
        concept_id="TU_PHU_VU_TUONG",
        ontology_type=po.STAR_FAMILY,
        action=po.ACTION_RECLASSIFY,
        new_pattern_ids=("TU_PHU_VU_TUONG_FAMILY",),
        rationale=(
            "Không có hợp thành 紫府武相 trong 全書, và nguồn Việt duy nhất gọi tên bộ này định "
            "nghĩa 'hội hợp' là đồng cung HOẶC chiếu lẫn nhau — tức là một quan hệ họ hàng giữa các "
            "sao, không phải một hình học. Engine lại đang dò một hình học cụ thể (tam hợp + xung "
            "chiếu trên mọi trục) mà không nguồn nào phát biểu."
        ),
        source_basis="S2 EV_TPVT_1 (全書, không tìm thấy), EV_TPVT_2 (Vân Đằng §§2.9, 17.1, 17.4)",
        decision_status=po.DECISION_PRODUCT,
        requires_product_decision=True,
        semantic_change="Từ NAMED_PATTERN thành STAR_FAMILY: mô tả được, không được gọi là 'cách'.",
        expected_match_impact="RETIRED — không còn PatternMatch cho id này.",
        expected_narrative_impact=(
            "Bản luận không còn được gọi tên 'Tử Phủ Vũ Tướng' như một cách. PatternClaim tương ứng "
            "biến mất; đây là thay đổi người đọc nhìn thấy."
        ),
    ),
    po.ConceptDecision(
        concept_id="SAT_PHA_THAM",
        ontology_type=po.STAR_FAMILY,
        action=po.ACTION_SPLIT,
        new_pattern_ids=("SAT_PHA_THAM_FAMILY", "SAT_PHA_THAM_HOI_MENH"),
        rationale=(
            "Đây là phát hiện quan trọng nhất của S2.5. Vương Đình Chi nói thẳng: ba sao này VĨNH "
            "VIỄN hội chiếu nhau ở tam hợp — đó là cấu tạo của hệ sao, không phải một cấu hình hiếm. "
            "Nên detector hiện tại đúng trên MỌI lá số và vì thế không mang tin. Cái có thể mang tin "
            "là bộ ba có hội về CUNG ĐÍCH (Mệnh) hay không — nhưng định nghĩa đó mới chỉ thấy ở "
            "nguồn hạng ba, nên tách ra và để treo nguồn."
        ),
        source_basis="S2 EV_SPT_1 (全書, không có hợp thành), EV_SPT_2 (Vương Đình Chi 〈星曜雜談〉)",
        decision_status=po.DECISION_PRODUCT,
        requires_product_decision=True,
        semantic_change=(
            "Bộ ba trở thành STAR_FAMILY; bản có neo Mệnh tách thành một cách riêng, treo nguồn."
        ),
        expected_match_impact="RETIRED cho id cũ; bản neo Mệnh chưa được dò (SOURCE_PENDING).",
        expected_narrative_impact="Mất tên cách 'Sát Phá Tham' trong bản luận cho tới khi bản mới được duyệt.",
    ),
    po.ConceptDecision(
        concept_id="CO_NGUYET_DONG_LUONG",
        ontology_type=po.NAMED_PATTERN,
        action=po.ACTION_SPLIT,
        new_pattern_ids=("CO_NGUYET_DONG_LUONG_MENH_DAN_THAN",),
        rationale=(
            "Đây là cách duy nhất trong nhóm chính tinh có chính văn phát biểu điều kiện đầy đủ: "
            "「機月同梁作吏人，命在寅申方論」. Nó là NAMED_PATTERN thật, nhưng định nghĩa của engine "
            "thiếu đúng cái mệnh đề làm nên nó — ràng buộc cung Mệnh tại Dần/Thân."
        ),
        source_basis="S2 EV_CNDL_2 (全書 卷三), EV_CNDL_3 (Trung Châu 格局論 5-5, bốn cấu trúc cụ thể)",
        decision_status=po.DECISION_READY,
        semantic_change="Thêm ràng buộc cung Mệnh tại Dần/Thân; hình học đổi sang tam hợp.",
        expected_match_impact="COMPLETE_TO_ABSENT trên mọi lá số có Mệnh ngoài Dần/Thân.",
        expected_narrative_impact="Cách này sẽ xuất hiện ít hơn nhiều, và khi xuất hiện thì có nguồn.",
    ),
    po.ConceptDecision(
        concept_id="KHONG_KIEP_DONG_CUNG",
        ontology_type=po.DESCRIPTIVE_CONFIGURATION,
        action=po.ACTION_RECLASSIFY,
        new_pattern_ids=("KHONG_KIEP_DONG_CUNG_CONFIG",),
        rationale=(
            "Không tìm thấy tên cách 空劫同宮格 trong chính văn. Cái tìm được là LUẬT AN SAO (giờ Tý "
            "thì Kiếp–Không đều tại Hợi) — đúng loại nguồn mà S1/S2 nói là không dùng được để định "
            "nghĩa cách cục. Cấu hình vẫn xác định được và vẫn đáng ghi, chỉ là không có tên."
        ),
        source_basis="S2 EV_KKDC_1 (卷一〈問天空地劫〉), EV_KKDC_2 (卷二〈天空地劫訣〉 — nguồn an sao)",
        decision_status=po.DECISION_PRODUCT,
        requires_product_decision=True,
        semantic_change="Giữ nguyên phép dò, bỏ chữ 'cách'.",
        expected_match_impact="RETIRED khỏi pattern engine; giữ như cấu hình mô tả.",
        expected_narrative_impact="Vẫn nói được 'hai sao đồng cung', không nói được 'thành cách'.",
    ),
    po.ConceptDecision(
        concept_id="HOA_LINH_DONG_CUNG",
        ontology_type=po.DESCRIPTIVE_CONFIGURATION,
        action=po.ACTION_RECLASSIFY,
        new_pattern_ids=("HOA_LINH_DONG_CUNG_CONFIG",),
        rationale=(
            "「火鈴相遇」 không xác định là đồng cung, và cách CÓ TÊN mà cả chính văn lẫn Trung Châu "
            "công nhận cho cặp này là 火鈴夾命 — một hình học khác hẳn. Engine đang có cả hai, và chỉ "
            "cái sau có tên."
        ),
        source_basis="S2 EV_HLDC_1 (全書 卷三), EV_HLDC_2 (Vương Đình Chi 〈續星曜雜談〉)",
        decision_status=po.DECISION_PRODUCT,
        requires_product_decision=True,
        semantic_change="Giữ nguyên phép dò, bỏ chữ 'cách'.",
        expected_match_impact="RETIRED khỏi pattern engine; giữ như cấu hình mô tả.",
        expected_narrative_impact="Như trên.",
    ),
    po.ConceptDecision(
        concept_id="MA_DAU_DOI_KIEM",
        ontology_type=po.NAMED_PATTERN,
        action=po.ACTION_SPLIT,
        new_pattern_ids=("MA_DAU_DOI_KIEM_CLASSICAL", "MA_DAU_DOI_KIEM_ZHONGZHOU",
                         "MA_DAU_DOI_KIEM_VIETNAMESE"),
        rationale=(
            "Ba trường phái, ba định nghĩa, chỉ đồng ý ở lõi 'Kình Dương tại Ngọ'. Engine hiện thực "
            "hiện HỢP của cả ba — tức là không theo trường phái nào. Không hợp nhất; tách ba biến "
            "thể, mỗi cái khai trường phái của nó, rồi chọn một."
        ),
        source_basis="S2 EV_MDDK_2 (全書 卷三〈擎羊〉), EV_MDDK_3 (Trung Châu), EV_MDDK_4 (Vân Đằng §19.2.19)",
        decision_status=po.DECISION_PRODUCT,
        requires_product_decision=True,
        semantic_change="Từ một định nghĩa rộng thành ba biến thể hẹp, chọn một.",
        expected_match_impact=(
            "Biến thể nào cũng hẹp hơn hiện tại; bản Việt Nam đòi thêm Hình/Mã hội chiếu nên cần "
            "dữ kiện mới."
        ),
        expected_narrative_impact="Cách xuất hiện ít hơn, và mang tên trường phái.",
    ),
]

# --- The six flank concepts ------------------------------------------------------------------------

_FLANK_CONCEPTS = (
    ("GIAP_KINH_DA", "羊陀夾", "Kình Dương – Đà La",
     "Cách CÓ TÊN trong chính văn là 羊陀夾**忌** — đòi thêm HÓA KỴ ở cung đích, tức là một "
     "TRANSFORMATION_PATTERN chứ không phải một giáp cách thuần hình học. Mà Phase 3A lại cấm tứ "
     "hóa tham gia phán định tồn tại. Đây là mâu thuẫn KIẾN TRÚC, không phải một tham số thiếu."),
    ("GIAP_KHONG_KIEP", "空劫夾命", "Địa Không – Địa Kiếp",
     "「劫空夾命為敗局」 — cung đích là Mệnh. Ví dụ trong bản chuyển tự bị hỏng, nên vẫn cần bản in."),
    ("GIAP_HOA_LINH", "火鈴夾命", "Hỏa Tinh – Linh Tinh",
     "「火鈴夾命為敗局」 với ví dụ hai cung liền kề; Trung Châu xác nhận nhóm ba cặp sát tinh giáp cung."),
    ("GIAP_TA_HUU", "左右夾命", "Tả Phụ – Hữu Bật",
     "「左右夾命為貴格」 — cung đích là Mệnh; không đồng nghĩa với 左右同宮 hay 左右三方."),
    ("GIAP_XUONG_KHUC", "昌曲夾命", "Văn Xương – Văn Khúc",
     "「昌曲夾命最為奇」 — cung đích là Mệnh. Trung Châu coi lực của 相夾 yếu hơn — nhưng đó là ĐỊNH "
     "PHẨM, không thuộc S2.5."),
    ("GIAP_KHOI_VIET", "魁鉞夾命", "Thiên Khôi – Thiên Việt",
     "「魁鉞夾命為奇格」 — cung đích là Mệnh. Trung Châu dạy bản chặt hơn (貴星夾命) đòi thêm Ân "
     "Quang/Thiên Quý tọa thủ Mệnh."),
)

for _cid, _zh, _pair, _basis in _FLANK_CONCEPTS:
    DECISIONS.append(po.ConceptDecision(
        concept_id=_cid,
        ontology_type=po.FLANK_PATTERN,
        action=po.ACTION_SPLIT,
        new_pattern_ids=(f"{_cid}_MENH", f"{_cid}_CONFIG"),
        rationale=(
            f"Hình học giáp của engine ĐÚNG — đúng hai cung liền kề hai bên cung đích. Cái thiếu là "
            f"CUNG ĐÍCH: cách có tên trong chính văn là {_zh}, giáp **Mệnh**, còn engine đánh dấu "
            f"mọi cung bị giáp. Nên tách làm hai: một NAMED_PATTERN neo Mệnh, và giữ hình học "
            f"'giáp bất kỳ cung' làm DESCRIPTIVE_CONFIGURATION vì nó vẫn đúng và vẫn hữu ích."
        ),
        source_basis=f"S2 {_pair}: {_basis}",
        decision_status=po.DECISION_READY,
        requires_product_decision=(_cid in ("GIAP_KINH_DA", "GIAP_KHOI_VIET")),
        semantic_change="Thêm ràng buộc cung đích = Mệnh cho bản có tên; phần còn lại thành mô tả.",
        expected_match_impact="COMPLETE_TO_ABSENT ở mọi lá số mà cung bị giáp không phải Mệnh.",
        expected_narrative_impact=(
            "Tên cách chỉ còn được dùng khi đúng Mệnh bị giáp; các trường hợp khác vẫn mô tả được."
        ),
    ))

DECISIONS += [
    po.ConceptDecision(
        concept_id="VO_CHINH_DIEU",
        ontology_type=po.PALACE_STATE,
        action=po.ACTION_SPLIT,
        new_pattern_ids=("PALACE_VO_CHINH_DIEU", "MENH_VO_CHINH_DIEU"),
        rationale=(
            "Đúng ví dụ mà chính đề bài nêu. Chính văn xử lý 命無正曜 như một TRẠNG THÁI của cung "
            "Mệnh mà kết quả phụ thuộc Tài/Quan và tam phương; Trung Châu gọi thẳng nó là một 格. "
            "Hai nghĩa, hai id: PALACE_VO_CHINH_DIEU cho mọi cung (trạng thái, Phase 2 đã có), và "
            "MENH_VO_CHINH_DIEU cho cách có tên. Id cũ DEPRECATED — không được đổi nghĩa im lặng."
        ),
        source_basis="S2 EV_VCD_1/2 (全書 卷一《骨髓賦》, 卷三), EV_VCD_3 (Trung Châu 格局論 5-5)",
        decision_status=po.DECISION_READY,
        semantic_change="Một id mang hai nghĩa được tách thành hai id; id cũ ngừng dùng.",
        expected_match_impact=(
            "MENH_VO_CHINH_DIEU chỉ COMPLETE khi chính cung Mệnh vô chính diệu (1/12 số lần so với "
            "hiện tại); trạng thái của các cung khác chuyển sang lớp palace state."
        ),
        expected_narrative_impact="Chỉ Mệnh vô chính diệu mới được gọi là cách.",
    ),
    po.ConceptDecision(
        concept_id="CU_NHAT",
        ontology_type=po.PATTERN_FAMILY,
        action=po.ACTION_SPLIT,
        new_pattern_ids=("CU_NHAT_DONG_CUNG_CLASSICAL", "CU_NHAT_DONG_CUNG_ZHONGZHOU",
                         "CU_NHAT_CUNG_CHIEU"),
        rationale=(
            "Định nghĩa CÓ tồn tại và có hình học rõ, nhưng cái tên phủ ít nhất hai cấu trúc: đồng "
            "cung tại Dần/Thân, và 拱照 (Thái Dương Ngọ / Cự Môn Tuất). Không chọn giữa hai detector "
            "cũ của app — cả hai đều thiếu điều kiện Dần/Thân mà chính văn đòi, nên cả hai đều sai "
            "so với nguồn."
        ),
        source_basis="S2 EV_CN_2 (全書 卷三〈巨門〉), EV_CN_3 (Trung Châu 格局論 5-4: chỉ nhận Dần)",
        decision_status=po.DECISION_PRODUCT,
        requires_product_decision=True,
        semantic_change="Một tên → một family + ba cách con, mỗi cách một trường phái.",
        expected_match_impact="Chưa dò được cách nào cho tới khi một biến thể được duyệt.",
        expected_narrative_impact="Không đổi: 'Cự Nhật' hiện đã bị cổng xuất bản từ chối.",
    ),
    po.ConceptDecision(
        concept_id="NHAT_NGUYET",
        ontology_type=po.PATTERN_FAMILY,
        action=po.ACTION_SPLIT,
        new_pattern_ids=("NHAT_NGUYET_PHAN_BOI", "NHAT_NGUYET_CHIEU_BICH"),
        rationale=(
            "'Nhật Nguyệt' là tên họ của ít nhất bảy cấu trúc có tên riêng với hình học khác nhau "
            "và đôi khi mâu thuẫn. Gộp chúng thành một vị từ là sai ngay từ định danh. Đề xuất "
            "KHÔNG dựng cả bảy: chỉ hai cái có hình học phát biểu rõ nhất và kiểm được — 日月反背 "
            "(chính văn nêu đủ hai bộ vị trí) và Nhật Nguyệt chiếu bích (Vân Đằng nêu đủ cung đích "
            "và thế xung chiếu). Có tên trong sách không đủ là lý do để đưa vào sản phẩm."
        ),
        source_basis="S2 EV_NN_1..4; đặc biệt EV_NN_3 (卷三〈太陽太陰拱照〉) và EV_NN_4 (Vân Đằng §19.1.5)",
        decision_status=po.DECISION_PRODUCT,
        requires_product_decision=True,
        semantic_change="Không có định nghĩa chung; chỉ các cách con có tên.",
        expected_match_impact="Chưa dò được cách nào cho tới khi tập con được duyệt.",
        expected_narrative_impact="Không đổi.",
    ),
    po.ConceptDecision(
        concept_id="PHU_TUONG",
        ontology_type=po.STAR_FAMILY,
        action=po.ACTION_SPLIT,
        new_pattern_ids=("PHU_TUONG_FAMILY", "PHU_TUONG_TRIEU_VIEN_CLASSICAL",
                         "PHU_TUONG_TRIEU_VIEN_ZHONGZHOU", "PHU_TUONG_TRIEU_VIEN_VIETNAMESE"),
        rationale=(
            "'Phủ Tướng' trần trụi không phải cách: chính văn gọi hai sao là 'thần của áo cơm'. Cách "
            "có tên là 府相朝垣, và ba nguồn cho ba hình học khác nhau — nên là ba biến thể, không "
            "phải một định nghĩa gộp."
        ),
        source_basis="S2 EV_PT_1..4 (全書 卷一/卷三 — có chỗ chữ khả nghi; Trung Châu; Vân Đằng §19.2.5)",
        decision_status=po.DECISION_PRODUCT,
        requires_product_decision=True,
        semantic_change="Tên rút gọn bị bỏ; cách thật được đặt tên đúng và tách theo trường phái.",
        expected_match_impact="Chưa dò được cách nào cho tới khi một biến thể được duyệt.",
        expected_narrative_impact="Không đổi.",
    ),
    po.ConceptDecision(
        concept_id="LOC_QUYEN_KHOA",
        ontology_type=po.TRANSFORMATION_PATTERN,
        action=po.ACTION_RENAME,
        new_pattern_ids=("TAM_KY_GIA_HOI_CLASSICAL", "TAM_KY_GIA_HOI_ZHONGZHOU",
                         "TAM_KY_GIA_HOI_VIETNAMESE"),
        rationale=(
            "Mọi nguồn đồng ý ở điều quan trọng nhất: cách này neo vào MỘT CUNG ĐÍCH — 'ba hóa có "
            "mặt đâu đó trên bàn' không phải cách, đúng như ghi chú đã có trong registry. Khác nhau "
            "ở cung đích và ở chỗ phải tọa thủ hay chỉ cần hội. Và vì tứ hóa là THÀNH PHẦN ĐỊNH "
            "NGHĨA, đây là TRANSFORMATION_PATTERN — nó phải khai bảng tứ hóa đang chạy, nếu không "
            "cùng một hình học sẽ khớp những lá số khác nhau."
        ),
        source_basis="S2 EV_LQK_2 (全書 卷三〈科權祿〉), EV_LQK_3 (Trung Châu 三奇加會), EV_LQK_4 (Vân Đằng §19.2.23)",
        decision_status=po.DECISION_PRODUCT,
        requires_product_decision=True,
        semantic_change="Đổi tên theo cách có tên thật, tách ba biến thể, khai rõ tương tác tứ hóa.",
        expected_match_impact="Chưa dò được cách nào cho tới khi một biến thể được duyệt.",
        expected_narrative_impact="Không đổi.",
    ),
]


# --- 2. The V2 draft registry ---------------------------------------------------------------------

def _flank_entries() -> list[po.PatternDefinitionVariant]:
    out: list[po.PatternDefinitionVariant] = []
    for cid, zh, pair, _basis in _FLANK_CONCEPTS:
        extra_stars = ("Ân Quang", "Thiên Quý") if cid == "GIAP_KHOI_VIET" else ()
        expressible = po.expressibility(extra_stars)["expressible"] if extra_stars else True
        out.append(po.PatternDefinitionVariant(
            pattern_id=f"{cid}_MENH",
            variant_id=po.VARIANT_CLASSICAL,
            ontology_type=po.FLANK_PATTERN,
            display_name_vi=f"{pt.DEFINITIONS[cid].name_vi} (giáp Mệnh)",
            display_name_zh=zh,
            required_stars=_stars(cid),
            geometry=pt.GEOM_FLANK,
            target_palace_constraints=("cung đích phải là Mệnh",),
            school=_S_CLASSICAL,
            source_ids=(_ZWDS,),
            authority=ps.TIER_PRIMARY,
            source_status=ps.DEF_SOURCE_PENDING,
            migration_from_v1=cid,
            decision_status=po.DECISION_READY,
            shadow_rule=po.SHADOW_TARGET_MENH,
            note=("Hình học giáp không đổi; chỉ thêm ràng buộc cung đích. Canonical flank resolver "
                  "của Phase 2 dùng lại nguyên vẹn."),
        ))
        out.append(po.PatternDefinitionVariant(
            pattern_id=f"{cid}_CONFIG",
            variant_id=po.VARIANT_CLASSICAL,
            ontology_type=po.DESCRIPTIVE_CONFIGURATION,
            display_name_vi=f"{pt.DEFINITIONS[cid].name_vi} (bất kỳ cung)",
            required_stars=_stars(cid),
            geometry=pt.GEOM_FLANK,
            school=_S_CLASSICAL,
            source_ids=(),
            authority="",
            source_status=ps.DEF_SOURCE_NOT_FOUND,
            migration_from_v1=cid,
            decision_status=po.DECISION_READY,
            shadow_rule=po.SHADOW_NONE,
            note=("Chính là phép dò hiện tại, giữ nguyên nhưng thôi gọi là 'cách'. Không nguồn nào "
                  "đặt tên cho 'giáp một cung bất kỳ'."),
        ))
        if extra_stars:
            out.append(po.PatternDefinitionVariant(
                pattern_id="QUY_TINH_GIAP_MENH",
                variant_id=po.VARIANT_ZHONGZHOU,
                ontology_type=po.FLANK_PATTERN,
                display_name_vi="Quý tinh giáp Mệnh",
                display_name_zh="貴星夾命",
                required_stars=_stars(cid),
                geometry=pt.GEOM_FLANK,
                target_palace_constraints=("cung đích là Mệnh", "Ân Quang và Thiên Quý tọa thủ Mệnh"),
                school=_S_ZZ,
                source_ids=(_ZHONGZHOU,),
                authority=ps.TIER_SECONDARY,
                source_status=ps.DEF_SOURCE_PENDING,
                migration_from_v1=cid,
                decision_status=po.DECISION_PRODUCT,
                shadow_rule=po.SHADOW_NOT_EVALUABLE,
                expressible_today=expressible,
                blocking_prerequisite=(
                    "Ân Quang và Thiên Quý ĐƯỢC tuvi.py an (chúng có mặt trên lá số như phụ tinh), "
                    "nhưng KHÔNG có trong canon.ALL_STAR_CODES, nên PatternDefinition chưa được "
                    "phép nêu tên chúng. Đây là một dòng trong bảng sao chuẩn, không phải một tính "
                    "năng mới — S2 nói app 'không tính hai sao này', và điều đó SAI."
                ),
                note="Bản Trung Châu chặt hơn bản chính văn; không hợp nhất hai bản.",
            ))
    return out


V2_DRAFT: list[po.PatternDefinitionVariant] = [
    po.PatternDefinitionVariant(
        pattern_id="TU_PHU_VU_TUONG_FAMILY",
        variant_id=po.VARIANT_VIETNAMESE,
        ontology_type=po.STAR_FAMILY,
        display_name_vi="Tử Phủ Vũ Tướng (bộ sao)",
        display_name_zh="紫府武相",
        required_stars=_stars("TU_PHU_VU_TUONG"),
        geometry="",
        school=_S_VN,
        source_ids=(_VDTTL,),
        authority=ps.TIER_SECONDARY,
        source_status=ps.DEF_SOURCE_PENDING,
        migration_from_v1="TU_PHU_VU_TUONG",
        decision_status=po.DECISION_PRODUCT,
        shadow_rule=po.SHADOW_RETIRE,
        note="Bộ sao, không phải cách. 'Hội hợp' của Vân Đằng là đồng cung HOẶC chiếu.",
    ),
    po.PatternDefinitionVariant(
        pattern_id="SAT_PHA_THAM_FAMILY",
        variant_id=po.VARIANT_ZHONGZHOU,
        ontology_type=po.STAR_FAMILY,
        display_name_vi="Sát Phá Tham (tổ hợp cố định)",
        display_name_zh="殺破狼",
        required_stars=_stars("SAT_PHA_THAM"),
        geometry=pt.GEOM_PALACE_TRINE,
        school=_S_ZZ,
        source_ids=(_ZHONGZHOU,),
        authority=ps.TIER_SECONDARY,
        source_status=ps.DEF_SOURCE_PENDING,
        migration_from_v1="SAT_PHA_THAM",
        decision_status=po.DECISION_PRODUCT,
        shadow_rule=po.SHADOW_RETIRE,
        note=("Ba sao LUÔN hội chiếu nhau ở tam hợp theo cấu tạo hệ sao — phát hiện nó đúng trên "
              "mọi lá số, nên không mang tin."),
    ),
    po.PatternDefinitionVariant(
        pattern_id="SAT_PHA_THAM_HOI_MENH",
        variant_id=po.VARIANT_ZHONGZHOU,
        ontology_type=po.NAMED_PATTERN,
        display_name_vi="Sát Phá Tham hội Mệnh",
        display_name_zh="殺破狼格",
        required_stars=_stars("SAT_PHA_THAM"),
        geometry=pt.GEOM_PALACE_TRINE,
        target_palace_constraints=("bộ ba phải hội về cung Mệnh",),
        school=_S_ZZ,
        source_ids=(),
        authority=ps.TIER_TERTIARY,
        source_status=ps.DEF_SOURCE_PENDING,
        migration_from_v1="SAT_PHA_THAM",
        decision_status=po.DECISION_SOURCE_PENDING,
        shadow_rule=po.SHADOW_TARGET_MENH,
        note=("Chỉ thấy ở nguồn hạng ba. Ghi lại vì đây là phiên bản DUY NHẤT của bộ ba mang thông "
              "tin, nhưng không được dựng khi chưa có nguồn sách."),
    ),
    po.PatternDefinitionVariant(
        pattern_id="CO_NGUYET_DONG_LUONG_MENH_DAN_THAN",
        variant_id=po.VARIANT_CLASSICAL,
        ontology_type=po.NAMED_PATTERN,
        display_name_vi="Cơ Nguyệt Đồng Lương (Mệnh tại Dần/Thân)",
        display_name_zh="機月同梁作吏人",
        required_stars=_stars("CO_NGUYET_DONG_LUONG"),
        geometry=pt.GEOM_PALACE_TRINE,
        target_palace_constraints=("bốn sao phân bố trên tam hợp của Mệnh",),
        branch_constraints=("Mệnh tại Dần hoặc Thân",),
        school=_S_CLASSICAL,
        source_ids=(_ZWDS, _ZHONGZHOU),
        authority=ps.TIER_PRIMARY,
        source_status=ps.DEF_SOURCE_PENDING,
        migration_from_v1="CO_NGUYET_DONG_LUONG",
        decision_status=po.DECISION_READY,
        shadow_rule=po.SHADOW_MENH_BRANCH,
        shadow_branches=(DAN, THAN),
        note="Điều kiện 命在寅申方論 là của chính văn, và Trung Châu cho đúng bốn cấu trúc tam hợp.",
    ),
    po.PatternDefinitionVariant(
        pattern_id="KHONG_KIEP_DONG_CUNG_CONFIG",
        variant_id=po.VARIANT_CLASSICAL,
        ontology_type=po.DESCRIPTIVE_CONFIGURATION,
        display_name_vi="Không Kiếp đồng cung (cấu hình)",
        required_stars=_stars("KHONG_KIEP_DONG_CUNG"),
        geometry=pt.GEOM_SAME_PALACE,
        school=_S_CLASSICAL,
        source_ids=(),
        authority="",
        source_status=ps.DEF_SOURCE_NOT_FOUND,
        migration_from_v1="KHONG_KIEP_DONG_CUNG",
        decision_status=po.DECISION_PRODUCT,
        shadow_rule=po.SHADOW_NONE,
        note="Phép dò giữ nguyên; bỏ chữ 'cách'.",
    ),
    po.PatternDefinitionVariant(
        pattern_id="HOA_LINH_DONG_CUNG_CONFIG",
        variant_id=po.VARIANT_CLASSICAL,
        ontology_type=po.DESCRIPTIVE_CONFIGURATION,
        display_name_vi="Hỏa Linh đồng cung (cấu hình)",
        required_stars=_stars("HOA_LINH_DONG_CUNG"),
        geometry=pt.GEOM_SAME_PALACE,
        school=_S_CLASSICAL,
        source_ids=(),
        authority="",
        source_status=ps.DEF_SOURCE_NOT_FOUND,
        migration_from_v1="HOA_LINH_DONG_CUNG",
        decision_status=po.DECISION_PRODUCT,
        shadow_rule=po.SHADOW_NONE,
        note="Phép dò giữ nguyên; bỏ chữ 'cách'. Cách có tên của cặp này là 火鈴夾命.",
    ),
    po.PatternDefinitionVariant(
        pattern_id="MA_DAU_DOI_KIEM_CLASSICAL",
        variant_id=po.VARIANT_CLASSICAL,
        ontology_type=po.NAMED_PATTERN,
        display_name_vi="Mã đầu đới kiếm (chính văn)",
        display_name_zh="馬頭帶劍",
        required_stars=_stars("MA_DAU_DOI_KIEM"),
        geometry=pt.GEOM_FIXED_BRANCH,
        branch_constraints=("Kình Dương cư Ngọ",),
        school=_S_CLASSICAL,
        source_ids=(_ZWDS,),
        authority=ps.TIER_PRIMARY,
        source_status=ps.DEF_SOURCE_PENDING,
        migration_from_v1="MA_DAU_DOI_KIEM",
        decision_status=po.DECISION_PRODUCT,
        shadow_rule=po.SHADOW_NONE,
        note="Bằng đúng định nghĩa engine đang chạy — nhưng chỉ vì đây là bản rộng nhất trong ba bản.",
    ),
    po.PatternDefinitionVariant(
        pattern_id="MA_DAU_DOI_KIEM_ZHONGZHOU",
        variant_id=po.VARIANT_ZHONGZHOU,
        ontology_type=po.NAMED_PATTERN,
        display_name_vi="Mã đầu đới kiếm (Trung Châu)",
        display_name_zh="馬頭帶劍",
        required_stars=_stars("MA_DAU_DOI_KIEM"),
        geometry=pt.GEOM_FIXED_BRANCH,
        target_palace_constraints=("Mệnh tại Ngọ", "Kình độc thủ, không có chính tinh đồng độ"),
        branch_constraints=("Mệnh tại Ngọ",),
        school=_S_ZZ,
        source_ids=(_ZHONGZHOU,),
        authority=ps.TIER_SECONDARY,
        source_status=ps.DEF_SOURCE_PENDING,
        migration_from_v1="MA_DAU_DOI_KIEM",
        decision_status=po.DECISION_PRODUCT,
        shadow_rule=po.SHADOW_MENH_BRANCH,
        shadow_branches=(NGO,),
        note="Bản chặt nhất: Mệnh tại Ngọ, Kình độc thủ, vô chính diệu.",
    ),
    po.PatternDefinitionVariant(
        pattern_id="MA_DAU_DOI_KIEM_VIETNAMESE",
        variant_id=po.VARIANT_VIETNAMESE,
        ontology_type=po.NAMED_PATTERN,
        display_name_vi="Mã đầu đới kiếm (Vân Đằng)",
        required_stars=_stars("MA_DAU_DOI_KIEM") + ("THIEN_HINH", "THIEN_MA"),
        geometry=pt.GEOM_FIXED_BRANCH,
        target_palace_constraints=("cung đích là Mệnh hoặc Quan Lộc, tại Ngọ",
                                   "Thiên Hình và Thiên Mã hội chiếu"),
        branch_constraints=("cung đích tại Ngọ",),
        school=_S_VN,
        source_ids=(_VDTTL,),
        authority=ps.TIER_SECONDARY,
        source_status=ps.DEF_SOURCE_PENDING,
        migration_from_v1="MA_DAU_DOI_KIEM",
        decision_status=po.DECISION_PRODUCT,
        shadow_rule=po.SHADOW_NOT_EVALUABLE,
        blocking_prerequisite=(
            "Cần điều kiện hội chiếu của Thiên Hình và Thiên Mã — PatternMatch V1 không mang dữ "
            "kiện đó. Hai sao ĐỀU có trong canon.ALL_STAR_CODES nên định nghĩa này dựng được, chỉ "
            "là shadow evaluator không suy ra được từ match cũ."
        ),
        note="Là biến thể duy nhất khớp dòng nguồn Việt Nam mà ruleset của app đang khai.",
    ),
]

V2_DRAFT += _flank_entries()

V2_DRAFT += [
    po.PatternDefinitionVariant(
        pattern_id="PALACE_VO_CHINH_DIEU",
        variant_id=po.VARIANT_CLASSICAL,
        ontology_type=po.PALACE_STATE,
        display_name_vi="Vô chính diệu (trạng thái cung)",
        display_name_zh="無正曜",
        geometry=pt.GEOM_PALACE_STATE,
        resident_policy=pt.RESIDENT_NOT_APPLICABLE,
        school=_S_CLASSICAL,
        source_ids=(_ZWDS,),
        authority=ps.TIER_PRIMARY,
        source_status=ps.DEF_SOURCE_PENDING,
        migration_from_v1="VO_CHINH_DIEU",
        decision_status=po.DECISION_READY,
        shadow_rule=po.SHADOW_RETIRE,
        note="Phase 2 đã có sẵn dữ kiện này; nó không cần một PatternMatch để tồn tại.",
    ),
    po.PatternDefinitionVariant(
        pattern_id="MENH_VO_CHINH_DIEU",
        variant_id=po.VARIANT_CLASSICAL,
        ontology_type=po.NAMED_PATTERN,
        display_name_vi="Mệnh vô chính diệu",
        display_name_zh="命無正曜",
        geometry=pt.GEOM_PALACE_STATE,
        target_palace_constraints=("cung Mệnh không có chính tinh tọa thủ",),
        resident_policy=pt.RESIDENT_NOT_APPLICABLE,
        school=_S_CLASSICAL,
        source_ids=(_ZWDS, _ZHONGZHOU),
        authority=ps.TIER_PRIMARY,
        source_status=ps.DEF_SOURCE_PENDING,
        migration_from_v1="VO_CHINH_DIEU",
        decision_status=po.DECISION_READY,
        shadow_rule=po.SHADOW_TARGET_MENH,
        note=("Id MỚI, không tái dùng VO_CHINH_DIEU: nghĩa đã đổi. Mượn sao đối cung vẫn là thủ tục "
              "LUẬN GIẢI, không phải điều kiện hình thành — cả ba nguồn thống nhất điểm này."),
    ),
    po.PatternDefinitionVariant(
        pattern_id="CU_NHAT",
        variant_id="",
        ontology_type=po.PATTERN_FAMILY,
        display_name_vi="Cự Nhật (họ cách)",
        display_name_zh="巨日",
        migration_from_v1="CU_NHAT",
        decision_status=po.DECISION_PRODUCT,
        shadow_rule=po.SHADOW_NOT_EVALUABLE,
        blocking_prerequisite="Chưa chọn biến thể; family không bao giờ được dò như một cách.",
        note="Con: CU_NHAT_DONG_CUNG_CLASSICAL, CU_NHAT_DONG_CUNG_ZHONGZHOU, CU_NHAT_CUNG_CHIEU.",
    ),
    po.PatternDefinitionVariant(
        pattern_id="CU_NHAT_DONG_CUNG_CLASSICAL",
        variant_id=po.VARIANT_CLASSICAL,
        ontology_type=po.NAMED_PATTERN,
        display_name_vi="Cự Nhật đồng cung (Dần/Thân)",
        display_name_zh="巨日同宮",
        required_stars=_stars("CU_NHAT"),
        geometry=pt.GEOM_SAME_PALACE,
        target_palace_constraints=("Mệnh tại chính cung đó",),
        branch_constraints=("Dần hoặc Thân",),
        school=_S_CLASSICAL,
        source_ids=(_ZWDS,),
        authority=ps.TIER_PRIMARY,
        source_status=ps.DEF_SOURCE_PENDING,
        migration_from_v1="CU_NHAT",
        decision_status=po.DECISION_PRODUCT,
        shadow_rule=po.SHADOW_NOT_EVALUABLE,
        blocking_prerequisite="Cách chưa từng được dò ở V1, nên không có match cũ để so.",
    ),
    po.PatternDefinitionVariant(
        pattern_id="CU_NHAT_DONG_CUNG_ZHONGZHOU",
        variant_id=po.VARIANT_ZHONGZHOU,
        ontology_type=po.NAMED_PATTERN,
        display_name_vi="Cự Nhật đồng cung (chỉ Dần)",
        display_name_zh="巨日同宮",
        required_stars=_stars("CU_NHAT"),
        geometry=pt.GEOM_SAME_PALACE,
        target_palace_constraints=("Mệnh tại chính cung đó",),
        branch_constraints=("chỉ Dần",),
        school=_S_ZZ,
        source_ids=(_ZHONGZHOU,),
        authority=ps.TIER_SECONDARY,
        source_status=ps.DEF_SOURCE_PENDING,
        migration_from_v1="CU_NHAT",
        decision_status=po.DECISION_PRODUCT,
        shadow_rule=po.SHADOW_NOT_EVALUABLE,
        blocking_prerequisite="Như trên.",
        note="Trung Châu loại Thân vì Thái Dương đã suy ở đó.",
    ),
    po.PatternDefinitionVariant(
        pattern_id="CU_NHAT_CUNG_CHIEU",
        variant_id=po.VARIANT_CLASSICAL,
        ontology_type=po.NAMED_PATTERN,
        display_name_vi="Cự Nhật củng chiếu",
        display_name_zh="巨日拱照",
        required_stars=_stars("CU_NHAT"),
        geometry=pt.GEOM_PALACE_TRINE_WITH_OPPOSITION,
        school=_S_CLASSICAL,
        source_ids=(_ZWDS,),
        authority=ps.TIER_PRIMARY,
        source_status=ps.DEF_SOURCE_PENDING,
        migration_from_v1="CU_NHAT",
        decision_status=po.DECISION_PRODUCT,
        shadow_rule=po.SHADOW_NOT_EVALUABLE,
        blocking_prerequisite="Như trên.",
        note="Chính văn nêu ví dụ Thái Dương Ngọ / Cự Môn Tuất — một cách RIÊNG, không phải bản rộng.",
    ),
    po.PatternDefinitionVariant(
        pattern_id="NHAT_NGUYET",
        variant_id="",
        ontology_type=po.PATTERN_FAMILY,
        display_name_vi="Nhật Nguyệt (họ cách)",
        display_name_zh="日月",
        migration_from_v1="NHAT_NGUYET",
        decision_status=po.DECISION_PRODUCT,
        shadow_rule=po.SHADOW_NOT_EVALUABLE,
        blocking_prerequisite="Family không bao giờ được dò như một cách.",
        note=("Con có tên trong nguồn: 日月同臨, 日月同宮, 日月並明, 日月會明, 日月照壁, 明珠出海, "
              "日月反背. Đề xuất chỉ dựng hai."),
    ),
    po.PatternDefinitionVariant(
        pattern_id="NHAT_NGUYET_PHAN_BOI",
        variant_id=po.VARIANT_CLASSICAL,
        ontology_type=po.NAMED_PATTERN,
        display_name_vi="Nhật Nguyệt phản bối",
        display_name_zh="日月反背",
        required_stars=("THAI_DUONG", "THAI_AM"),
        geometry=pt.GEOM_OPPOSITION,
        branch_constraints=("Thái Dương Tuất – Thái Âm Thìn", "hoặc Thái Dương Tý – Thái Âm Ngọ"),
        school=_S_CLASSICAL,
        source_ids=(_ZWDS,),
        authority=ps.TIER_PRIMARY,
        source_status=ps.DEF_SOURCE_PENDING,
        migration_from_v1="NHAT_NGUYET",
        decision_status=po.DECISION_PRODUCT,
        shadow_rule=po.SHADOW_NOT_EVALUABLE,
        blocking_prerequisite="Chưa từng được dò ở V1.",
        note=("Chính văn nêu đủ hai bộ vị trí VÀ cảnh báo không được dán nhãn bừa — hiếm khi một "
              "cách tự mang sẵn giới hạn của nó như vậy."),
    ),
    po.PatternDefinitionVariant(
        pattern_id="NHAT_NGUYET_CHIEU_BICH",
        variant_id=po.VARIANT_VIETNAMESE,
        ontology_type=po.NAMED_PATTERN,
        display_name_vi="Nhật Nguyệt chiếu bích",
        display_name_zh="日月照壁",
        required_stars=("THAI_DUONG", "THAI_AM"),
        geometry=pt.GEOM_OPPOSITION,
        target_palace_constraints=("cung đích (Mệnh/Điền/Tài) tại Sửu hoặc Mùi",),
        branch_constraints=("Nhật–Nguyệt đồng cung ở cung xung chiếu",),
        school=_S_VN,
        source_ids=(_VDTTL,),
        authority=ps.TIER_SECONDARY,
        source_status=ps.DEF_SOURCE_PENDING,
        migration_from_v1="NHAT_NGUYET",
        decision_status=po.DECISION_PRODUCT,
        shadow_rule=po.SHADOW_NOT_EVALUABLE,
        blocking_prerequisite="Chưa từng được dò ở V1.",
    ),
    po.PatternDefinitionVariant(
        pattern_id="PHU_TUONG_FAMILY",
        variant_id=po.VARIANT_CLASSICAL,
        ontology_type=po.STAR_FAMILY,
        display_name_vi="Phủ Tướng (bộ sao)",
        display_name_zh="府相",
        required_stars=_stars("PHU_TUONG"),
        school=_S_CLASSICAL,
        source_ids=(_ZWDS,),
        authority=ps.TIER_PRIMARY,
        source_status=ps.DEF_SOURCE_NOT_FOUND,
        migration_from_v1="PHU_TUONG",
        decision_status=po.DECISION_READY,
        shadow_rule=po.SHADOW_RETIRE,
        note="「天府天相乃為衣祿之神」 — mô tả chức năng cặp sao, không phải một cách có tên.",
    ),
    po.PatternDefinitionVariant(
        pattern_id="PHU_TUONG_TRIEU_VIEN_CLASSICAL",
        variant_id=po.VARIANT_CLASSICAL,
        ontology_type=po.NAMED_PATTERN,
        display_name_vi="Phủ Tướng triều viên (chính văn)",
        display_name_zh="府相朝垣",
        required_stars=_stars("PHU_TUONG"),
        geometry=pt.GEOM_PALACE_TRINE_WITH_OPPOSITION,
        target_palace_constraints=("Mệnh tại Dần/Thân", "thế triều của Tài/Quan"),
        branch_constraints=("Dần hoặc Thân",),
        school=_S_CLASSICAL,
        source_ids=(_ZWDS,),
        authority=ps.TIER_PRIMARY,
        source_status=ps.DEF_SOURCE_CONFLICT,
        migration_from_v1="PHU_TUONG",
        decision_status=po.DECISION_SOURCE_CONFLICT,
        shadow_rule=po.SHADOW_NOT_EVALUABLE,
        blocking_prerequisite="Câu 「府相在財帛宮」 khả nghi — phải đối chiếu bản in trước.",
    ),
    po.PatternDefinitionVariant(
        pattern_id="PHU_TUONG_TRIEU_VIEN_ZHONGZHOU",
        variant_id=po.VARIANT_ZHONGZHOU,
        ontology_type=po.NAMED_PATTERN,
        display_name_vi="Phủ Tướng triều viên (Trung Châu)",
        display_name_zh="府相朝垣格",
        required_stars=_stars("PHU_TUONG"),
        geometry=pt.GEOM_PALACE_TRINE_WITH_OPPOSITION,
        target_palace_constraints=("Thiên Phủ và Thiên Tướng hội chiếu cung Mệnh",),
        school=_S_ZZ,
        source_ids=(_ZHONGZHOU,),
        authority=ps.TIER_SECONDARY,
        source_status=ps.DEF_SOURCE_PENDING,
        migration_from_v1="PHU_TUONG",
        decision_status=po.DECISION_PRODUCT,
        shadow_rule=po.SHADOW_NOT_EVALUABLE,
        blocking_prerequisite="Chưa từng được dò ở V1.",
        note="Ví dụ: Mệnh Ngọ, Thiên Phủ Tuất, Thiên Tướng Dần — cùng tam hợp Dần–Ngọ–Tuất.",
    ),
    po.PatternDefinitionVariant(
        pattern_id="PHU_TUONG_TRIEU_VIEN_VIETNAMESE",
        variant_id=po.VARIANT_VIETNAMESE,
        ontology_type=po.NAMED_PATTERN,
        display_name_vi="Phủ Tướng triều viên (Vân Đằng)",
        required_stars=_stars("PHU_TUONG"),
        geometry=pt.GEOM_PALACE_TRINE_WITH_OPPOSITION,
        target_palace_constraints=("cung đích là Mệnh hoặc Quan Lộc",
                                   "một sao tọa thủ, sao kia chiếu"),
        school=_S_VN,
        source_ids=(_VDTTL,),
        authority=ps.TIER_SECONDARY,
        source_status=ps.DEF_SOURCE_PENDING,
        migration_from_v1="PHU_TUONG",
        decision_status=po.DECISION_PRODUCT,
        shadow_rule=po.SHADOW_NOT_EVALUABLE,
        blocking_prerequisite="Chưa từng được dò ở V1.",
    ),
    po.PatternDefinitionVariant(
        pattern_id="TAM_KY_GIA_HOI_CLASSICAL",
        variant_id=po.VARIANT_CLASSICAL,
        ontology_type=po.TRANSFORMATION_PATTERN,
        display_name_vi="Khoa Quyền Lộc củng (chính văn)",
        display_name_zh="科權祿拱",
        required_transformations=("HOA_LOC", "HOA_QUYEN", "HOA_KHOA"),
        geometry=pt.GEOM_PALACE_TRINE_WITH_OPPOSITION,
        target_palace_constraints=("hội về cung Mệnh (ở Mệnh là tốt nhất, tam phương là thứ)",),
        school=_S_CLASSICAL,
        source_ids=(_ZWDS,),
        authority=ps.TIER_PRIMARY,
        source_status=ps.DEF_SOURCE_PENDING,
        migration_from_v1="LOC_QUYEN_KHOA",
        decision_status=po.DECISION_PRODUCT,
        shadow_rule=po.SHADOW_NOT_EVALUABLE,
        blocking_prerequisite=(
            "Phase 3A CẤM tứ hóa tham gia phán định tồn tại, nên cách này không dựng được trong "
            "kiến trúc hiện tại — cần quyết định kiến trúc, không phải thêm tham số."
        ),
    ),
    po.PatternDefinitionVariant(
        pattern_id="TAM_KY_GIA_HOI_ZHONGZHOU",
        variant_id=po.VARIANT_ZHONGZHOU,
        ontology_type=po.TRANSFORMATION_PATTERN,
        display_name_vi="Tam kỳ gia hội (Trung Châu)",
        display_name_zh="三奇加會格",
        required_transformations=("HOA_LOC", "HOA_QUYEN", "HOA_KHOA"),
        geometry=pt.GEOM_PALACE_TRINE_WITH_OPPOSITION,
        target_palace_constraints=("Hóa Lộc tọa thủ Mệnh", "Quyền và Khoa hội về từ tam phương"),
        school=_S_ZZ,
        source_ids=(_ZHONGZHOU,),
        authority=ps.TIER_SECONDARY,
        source_status=ps.DEF_SOURCE_PENDING,
        migration_from_v1="LOC_QUYEN_KHOA",
        decision_status=po.DECISION_PRODUCT,
        shadow_rule=po.SHADOW_NOT_EVALUABLE,
        blocking_prerequisite="Như trên.",
        note="Cùng trường phái với bảng tứ hóa app đang chạy — điểm cộng nhất quán duy nhất trong ba.",
    ),
    po.PatternDefinitionVariant(
        pattern_id="TAM_KY_GIA_HOI_VIETNAMESE",
        variant_id=po.VARIANT_VIETNAMESE,
        ontology_type=po.TRANSFORMATION_PATTERN,
        display_name_vi="Khoa Quyền Lộc củng (Vân Đằng)",
        required_transformations=("HOA_LOC", "HOA_QUYEN", "HOA_KHOA"),
        geometry=pt.GEOM_PALACE_TRINE_WITH_OPPOSITION,
        target_palace_constraints=("cung đích là Mệnh hoặc Quan Lộc", "cả ba hội chiếu"),
        school=_S_VN,
        source_ids=(_VDTTL,),
        authority=ps.TIER_SECONDARY,
        source_status=ps.DEF_SOURCE_PENDING,
        migration_from_v1="LOC_QUYEN_KHOA",
        decision_status=po.DECISION_PRODUCT,
        shadow_rule=po.SHADOW_NOT_EVALUABLE,
        blocking_prerequisite="Như trên.",
    ),
]


# --- 3. Migration map ------------------------------------------------------------------------------

MIGRATIONS: list[po.PatternMigrationDecision] = [
    po.PatternMigrationDecision(
        old_pattern_id=decision.concept_id,
        action=decision.action,
        new_pattern_ids=decision.new_pattern_ids,
        semantic_change=decision.semantic_change,
        expected_match_impact=decision.expected_match_impact,
        expected_narrative_impact=decision.expected_narrative_impact,
        source_basis=decision.source_basis,
        requires_product_decision=decision.requires_product_decision,
    )
    for decision in DECISIONS
]


# --- 4. Product decisions --------------------------------------------------------------------------

PRODUCT_DECISIONS: list[po.ProductDecision] = [
    po.ProductDecision(
        decision_id="D1_TU_PHU_VU_TUONG",
        question="Tử Phủ Vũ Tướng là star family hay cách cục, và có neo vào Mệnh không?",
        options=("RECLASSIFY_STAR_FAMILY", "KEEP_AS_NAMED_PATTERN_ANCHORED_TO_MENH",
                 "KEEP_CURRENT"),
        evidence_for_each_option=(
            "Không có hợp thành 紫府武相 trong 全書; Vân Đằng định nghĩa 'hội hợp' là đồng cung HOẶC "
            "chiếu — đó là quan hệ họ hàng, không phải hình học.",
            "Vân Đằng có xếp bộ này vào 'phi thường cách' cho cung MỆNH, nên một bản neo Mệnh không "
            "phải bịa; nhưng hình học vẫn không được phát biểu.",
            "Không có bằng chứng nào ủng hộ hình học hiện tại (mọi trục của bàn, không neo cung).",
        ),
        recommended_option="RECLASSIFY_STAR_FAMILY",
        recommendation_reason=(
            "Không nguồn nào phát biểu một hình học cho tên này. Giữ nó làm cách cục nghĩa là tiếp "
            "tục khẳng định một mệnh đề không ai đưa ra."
        ),
        confidence=po.CONFIDENCE_MEDIUM,
        consequences="Bản luận mất một tên cách quen thuộc với người đọc Việt Nam.",
    ),
    po.ProductDecision(
        decision_id="D2_SAT_PHA_THAM",
        question="Sát Phá Tham nên là gì, khi ba sao vốn luôn nằm tam hợp?",
        options=("RECLASSIFY_STAR_FAMILY", "NAMED_PATTERN_ANCHORED_TO_MENH", "KEEP_CURRENT"),
        evidence_for_each_option=(
            "Vương Đình Chi: ba sao 'vĩnh viễn hội chiếu nhau ở tam hợp' — nên detector hiện tại "
            "đúng trên mọi lá số.",
            "Định nghĩa 'hội về Mệnh' có mang thông tin, nhưng mới chỉ thấy ở nguồn hạng ba.",
            "Giữ nguyên nghĩa là tiếp tục công bố một mệnh đề luôn đúng như thể nó là một phát hiện.",
        ),
        recommended_option="RECLASSIFY_STAR_FAMILY",
        recommendation_reason=(
            "Một phép dò đúng trên mọi lá số không phải là một phép dò. Bản neo Mệnh nên chờ nguồn "
            "sách chứ không nên được dựng vội để giữ lại cái tên."
        ),
        confidence=po.CONFIDENCE_HIGH,
        consequences="Mất tên cách trong bản luận; đổi lại, không còn công bố một điều hiển nhiên.",
    ),
    po.ProductDecision(
        decision_id="D3_CONJUNCTIONS",
        question="Không Kiếp / Hỏa Linh đồng cung: cách cục hay cấu hình mô tả?",
        options=("DESCRIPTIVE_CONFIGURATION", "KEEP_AS_NAMED_PATTERN"),
        evidence_for_each_option=(
            "Không tìm thấy tên cách trong chính văn; thứ tìm được là luật AN SAO, và cách có tên "
            "của cặp Hỏa–Linh lại là 火鈴夾命 — hình học khác.",
            "Không có bằng chứng nguồn; chỉ có quán tính của bản hiện tại.",
        ),
        recommended_option="DESCRIPTIVE_CONFIGURATION",
        recommendation_reason="Giữ nguyên phép dò, bỏ chữ 'cách'. Không mất gì ngoài một khẳng định sai.",
        confidence=po.CONFIDENCE_HIGH,
        consequences="Bản luận vẫn nói được hai sao đồng cung, chỉ không gọi là cách.",
    ),
    po.ProductDecision(
        decision_id="D4_MA_DAU_DOI_KIEM",
        question="Mã đầu đới kiếm theo trường phái nào?",
        options=("CLASSICAL (擎羊居午)", "ZHONGZHOU (Mệnh tại Ngọ, Kình độc thủ, vô chính diệu)",
                 "VIETNAMESE (Mệnh/Quan tại Ngọ, Kình tọa thủ, Hình–Mã hội chiếu)"),
        evidence_for_each_option=(
            "全書 卷三〈擎羊〉 — nhưng câu chữ ít tính định nghĩa; đây cũng là bản rộng nhất, và trùng "
            "với engine hiện tại.",
            "Trung Châu phát biểu rõ ràng nhất và chặt nhất; cùng trường phái với bảng tứ hóa app dùng.",
            "Vân Đằng §19.2.19 — cùng dòng với nguồn ĐỘ SÁNG mà app đã khai; Thiên Hình và Thiên Mã "
            "đều đã có trong bảng sao chuẩn nên dựng được ngay.",
        ),
        recommended_option="VIETNAMESE (Mệnh/Quan tại Ngọ, Kình tọa thủ, Hình–Mã hội chiếu)",
        recommendation_reason=(
            "Ruleset của app tự khai là bản lai Việt Nam và đã dùng Vân Đằng cho độ sáng; lấy định "
            "nghĩa cách cục từ cùng tác phẩm là lựa chọn ít pha trộn trường phái nhất, và nó dựng "
            "được bằng những sao đã có."
        ),
        confidence=po.CONFIDENCE_MEDIUM,
        consequences=(
            "Cách sẽ hiếm hơn nhiều so với hiện tại. Nếu chọn Trung Châu thì nhất quán với tứ hóa "
            "nhưng lệch với độ sáng."
        ),
    ),
    po.ProductDecision(
        decision_id="D5_FLANK_TARGET",
        question="Sáu giáp cách có bắt buộc cung đích là Mệnh không?",
        options=("SPLIT: named-pattern giáp Mệnh + descriptive giáp bất kỳ cung",
                 "KEEP: giáp bất kỳ cung vẫn là cách", "RESTRICT: chỉ giữ giáp Mệnh"),
        evidence_for_each_option=(
            "Cả sáu câu trong 卷三 đều là 夾**命** kèm ví dụ; hình học giáp của engine thì đã đúng.",
            "Không có nguồn nào đặt tên cho 'giáp một cung bất kỳ'.",
            "Đúng nguồn, nhưng vứt đi một dữ kiện hình học đang dùng được.",
        ),
        recommended_option="SPLIT: named-pattern giáp Mệnh + descriptive giáp bất kỳ cung",
        recommendation_reason=(
            "Giữ được toàn bộ thông tin, trong khi chỉ cái có nguồn mới được mang tên. Không phải "
            "chọn giữa đúng và hữu ích."
        ),
        confidence=po.CONFIDENCE_HIGH,
        consequences="Tên cách xuất hiện ít hơn hẳn; phần mô tả không đổi.",
    ),
    po.ProductDecision(
        decision_id="D6_KINH_DA_HOA_KY",
        question=(
            "Kình Đà giáp: cách có tên là 羊陀夾忌 (đòi Hóa Kỵ ở cung đích). Phase 3A cấm tứ hóa "
            "tham gia phán định tồn tại. Giải quyết thế nào?"
        ),
        options=("Định nghĩa là TRANSFORMATION_PATTERN, đánh giá ở một lớp được phép thấy tứ hóa",
                 "Giữ bản không có Hóa Kỵ và chấp nhận nó không phải cách có tên",
                 "Nới quy tắc Phase 3A"),
        evidence_for_each_option=(
            "Chính văn nói 羊陀夾忌為敗局; tứ hóa ở đây là THÀNH PHẦN ĐỊNH NGHĨA chứ không phải màu sắc.",
            "Đúng với kiến trúc hiện tại nhưng thì cái được dò không mang tên nào trong sách.",
            "Nới quy tắc sẽ mở lại đúng cánh cửa mà Phase 3A đóng: định phẩm rò vào phán định tồn tại.",
        ),
        recommended_option=(
            "Định nghĩa là TRANSFORMATION_PATTERN, đánh giá ở một lớp được phép thấy tứ hóa"
        ),
        recommendation_reason=(
            "Phân biệt được hai thứ dễ lẫn: tứ hóa như một PHẦN CỦA ĐỊNH NGHĨA (hợp lệ) và tứ hóa "
            "như một sự ĐỊNH PHẨM (Phase 3B). Nới quy tắc chung sẽ xoá mất phân biệt đó."
        ),
        confidence=po.CONFIDENCE_MEDIUM,
        consequences="Cần một lớp mới trong S2.6+; không phải một tham số thêm vào Phase 3A.",
    ),
    po.ProductDecision(
        decision_id="D7_VO_CHINH_DIEU",
        question="Vô chính diệu: PALACE_STATE, NAMED_PATTERN, hay cả hai với hai id?",
        options=("SPLIT thành PALACE_VO_CHINH_DIEU + MENH_VO_CHINH_DIEU",
                 "Chỉ PALACE_STATE", "Giữ một id như hiện nay"),
        evidence_for_each_option=(
            "Chính văn xử lý như trạng thái của cung Mệnh; Trung Châu gọi thẳng 命無正曜 là một 格. "
            "Hai nghĩa thật, hai id.",
            "Đúng với chính văn nhưng mất cái tên mà Trung Châu dạy.",
            "Một id đang mang hai nghĩa — chính là kiểu lỗi mà §9 của đề bài cấm.",
        ),
        recommended_option="SPLIT thành PALACE_VO_CHINH_DIEU + MENH_VO_CHINH_DIEU",
        recommendation_reason="Hai mệnh đề khác nhau thì phải có hai id, và id cũ phải ngừng dùng.",
        confidence=po.CONFIDENCE_HIGH,
        consequences="Chỉ Mệnh vô chính diệu mới được gọi là cách; các cung khác vẫn có trạng thái.",
    ),
    po.ProductDecision(
        decision_id="D8_NHAT_NGUYET_SUBSET",
        question="Nhật Nguyệt: dựng những cách con nào?",
        options=("Chỉ 日月反背 và Nhật Nguyệt chiếu bích", "Cả bảy cách con có tên",
                 "Chưa dựng cái nào"),
        evidence_for_each_option=(
            "Hai cách này có hình học phát biểu rõ nhất: chính văn nêu đủ hai bộ vị trí cho 反背, "
            "Vân Đằng nêu đủ cung đích và thế xung chiếu cho chiếu bích.",
            "Nhiều cách còn lại chỉ có tên mà không có hình học, hoặc mâu thuẫn giữa các nguồn.",
            "An toàn nhất, nhưng bỏ mất hai định nghĩa thực sự dùng được.",
        ),
        recommended_option="Chỉ 日月反背 và Nhật Nguyệt chiếu bích",
        recommendation_reason="Có tên trong sách không phải lý do để đưa vào sản phẩm; có hình học kiểm được thì có.",
        confidence=po.CONFIDENCE_MEDIUM,
        consequences="NHAT_NGUYET không bao giờ là một PatternDefinition; nó là một họ.",
    ),
    po.ProductDecision(
        decision_id="D9_TU_HOA_SCHOOL_POLICY",
        question="Cách dùng tứ hóa phải theo bảng tứ hóa nào?",
        options=("TRANSFORMATION_PATTERN_MUST_USE_ACTIVE_TU_HOA_SCHOOL",
                 "Cho phép định nghĩa mang bảng tứ hóa riêng của trường phái nó",
                 "Không có chính sách"),
        evidence_for_each_option=(
            "全書 卷二 cho can Canh là 太陽祿·武曲權·太陰科·天同忌, app chạy Trung Châu (Canh Khoa "
            "Thiên Phủ) — cùng một hình học sẽ khớp những lá số KHÁC NHAU tuỳ bảng.",
            "Trung thành với từng trường phái, nhưng một lá số sẽ mang hai bảng hóa cùng lúc và "
            "người đọc không thể biết cái nào đang nói.",
            "Chính là tình trạng hiện nay: im lặng trộn trường phái.",
        ),
        recommended_option="TRANSFORMATION_PATTERN_MUST_USE_ACTIVE_TU_HOA_SCHOOL",
        recommendation_reason=(
            "Một lá số chỉ nên có một bảng tứ hóa. Định nghĩa nào cần bảng khác thì phải khai "
            "SCHOOL_INTERACTION và chờ duyệt, chứ không lặng lẽ chạy bảng thứ hai."
        ),
        confidence=po.CONFIDENCE_HIGH,
        consequences=(
            "Bản Trung Châu của Tam kỳ gia hội hợp với bảng đang chạy; bản chính văn và bản Việt "
            "Nam sẽ cần khai tương tác trường phái."
        ),
    ),
]


# --- 5. Edition and school policy ------------------------------------------------------------------

EDITION_DECISION = {
    "candidateId": "ZWDS_XINYITANG_2017_FACSIMILE",
    "work": "紫微斗數全書（明末清初木刻真本）【原彩色本】",
    "publisher": "心一堂",
    "year": "2017-03-01",
    "isbn": "9789888266944",
    "recommendation": "ADOPT_AS_PRIMARY_CLASSICAL_PATTERN_WITNESS",
    "confidence": po.CONFIDENCE_MEDIUM,
    "conditions": [
        "Là nhân chứng CHÍNH cho biến thể CLASSICAL — KHÔNG phải nguồn duy nhất của ruleset.",
        "VIETNAMESE_VARIANT (Vân Đằng) và ZHONGZHOU_VARIANT (Vương Đình Chi) tồn tại độc lập và "
        "không bị ấn bản này phủ quyết.",
        "Không bản ghi nguồn nào được đặt VERIFIED trước khi có người mở đúng trang và đối chiếu; "
        "đến lúc đó mọi trích dẫn vẫn là SOURCE_PENDING.",
        "Trích dẫn phải mang TÊN THIÊN (卷三〈擎羊〉) bên cạnh số trang — tên thiên sống sót qua mọi "
        "lần sắp lại trang, số trang thì không.",
    ],
    "reason": (
        "Là ứng viên duy nhất tìm được có đủ nhan đề, nhà xuất bản, ngày, số trang và ISBN, và là "
        "facsimile của mộc bản thay vì bản in thạch bản thời Dân Quốc mà chính nhà xuất bản chứng "
        "minh là sai lệch nhiều (太陰居丑 thay vì 太陰居子, 帝皇局 thay vì 帝星局, sai ở bảng tứ hóa). "
        "Audit này đã trực tiếp vấp phải hai lỗi chuyển tự của bản Wikisource, nên nhu cầu một bản "
        "in cụ thể không còn là lý thuyết."
    ),
    "alternativeIfRejected": "育林 2020《重新斷義》 (ISBN 9789866677717) — sắp chữ lại, không phải facsimile.",
    "physicalVerificationRequired": True,
}

SCHOOL_POLICY = {
    "policyId": "TRANSFORMATION_PATTERN_MUST_USE_ACTIVE_TU_HOA_SCHOOL",
    "statement": (
        "Một TRANSFORMATION_PATTERN chỉ được đánh giá bằng bảng tứ hóa đang chạy của lá số. Định "
        "nghĩa nào đến từ trường phái khác phải khai SCHOOL_INTERACTION_REQUIRED và không được "
        "chạy cho tới khi có quyết định."
    ),
    "activeTuHoaSchool": "Trung Châu — Vương Đình Chi (WANG_TINGZHI_ZHONGZHOU_v1.0)",
    "conflictExample": (
        "全書 卷二 cho can Canh: 太陽祿·武曲權·太陰科·天同忌. App: Canh Khoa Thiên Phủ. Cùng một định "
        "nghĩa hình học sẽ khớp những lá số khác nhau tuỳ bảng nào đang chạy."
    ),
    "notImplemented": "S2.5 chỉ đề xuất chính sách; không có code nào thay đổi.",
}

SOURCE_GAPS = (
    {
        "gapId": "GAP_EDITION_PAGE",
        "detail": "Chưa có ấn bản in nào được mở ra đối chiếu, nên chưa mệnh đề nào đạt VERIFIED.",
        "blocks": "Toàn bộ 17 concept.",
        "resolution": "Mua/mượn bản 心一堂 2017 và đối chiếu từng thiên.",
    },
    {
        "gapId": "GAP_TRANSCRIPTION_DEFECTS",
        "detail": (
            "Bản chuyển tự Wikisource có lỗi ở đúng hai chỗ audit này cần: ví dụ 空劫夾命 (命 Hợi, "
            "劫 Tý, 空 cũng Hợi — không giáp được) và 府相朝垣 (「府相在財帛宮」)."
        ),
        "blocks": "GIAP_KHONG_KIEP_MENH, PHU_TUONG_TRIEU_VIEN_CLASSICAL",
        "resolution": "Đối chiếu bản in.",
    },
    {
        "gapId": "GAP_CANONICAL_STAR_TABLE",
        "detail": (
            "Ân Quang và Thiên Quý ĐƯỢC tuvi.py an nhưng KHÔNG có trong canon.ALL_STAR_CODES, nên "
            "bản Trung Châu 貴星夾命 chưa khai được. Đây là một dòng trong bảng sao chuẩn."
        ),
        "blocks": "QUY_TINH_GIAP_MENH",
        "resolution": "Thêm hai sao vào lớp dữ kiện chuẩn (không phải tính năng mới).",
    },
    {
        "gapId": "GAP_PHASE3A_TU_HOA_BAN",
        "detail": (
            "Phase 3A cấm tứ hóa tham gia phán định tồn tại, nên mọi TRANSFORMATION_PATTERN "
            "(羊陀夾忌, 三奇加會) không dựng được trong kiến trúc hiện tại."
        ),
        "blocks": "GIAP_KINH_DA (bản có tên), TAM_KY_GIA_HOI_*",
        "resolution": "Quyết định kiến trúc ở D6 — một lớp riêng, không phải nới quy tắc Phase 3A.",
    },
)

po.register(DECISIONS, V2_DRAFT, MIGRATIONS, PRODUCT_DECISIONS, EDITION_DECISION, SCHOOL_POLICY,
            SOURCE_GAPS)
