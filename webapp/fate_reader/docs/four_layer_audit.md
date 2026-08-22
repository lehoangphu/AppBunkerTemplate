# Fate Reader — audit bốn tầng: FACT → KNOWLEDGE → REASONING → PRESENTATION

**Câu hỏi:** map machinery hiện tại vào bốn tầng; Layer 3 có đang bị khoá quá cứng không; có chỗ nào
Layer 3 đang tự tạo astrology premise mới không; sửa nhỏ nhất để Layer 3 được đúng quyền của nó.

**Trả lời ngắn — không xây architecture mới.** Bốn tầng đã tồn tại và đã tách sạch. Layer 3 đã có
đúng bộ phép mà câu hỏi mô tả, và **không có combination nào bị đòi named rule/source một cách sai**
trong tám ca A–H. Không tìm thấy chỗ nào Layer 3 tạo astrology premise mới.

Tìm thấy **hai** khiếm khuyết thật, cả hai đều thuộc loại "Layer 3 làm chưa đúng quyền", không phải
"thiếu doctrine":

1. **Đã sửa** — `Firing.state_vi` phát ra một mệnh đề Layer 1 **sai** ("… thủ Mệnh") cho một sao
   không ở Mệnh. Đo được **13/13** trên một lá số, **38/38** trên ba lá số. Sửa một nhánh; **drift =
   0**, chứng minh bằng fingerprint claim giống hệt trước/sau.
2. **Dừng chờ review** — ca **D**: brightness của chính tinh chỉ nổ ở **Mệnh (1/14)**, dù fact có đủ ở
   cả 14 cung và meaning đã được duyệt. Đây là compositional conclusion bị chặn thật, nhưng sửa nó
   **làm app nói thêm** ở 13 cung, mà mục tiêu đã nói rõ không phải là nói nhiều hơn.

Mọi con số dưới đây đo trực tiếp trên engine đang chạy.

---

## 1. Mapping code hiện tại → bốn tầng

### Layer 1 — FACT

| Module | Vai trò |
| ------ | ------- |
| `tuvi.py` | An sao, cung, `_BRIGHTNESS` (14 chính tinh), Tứ Hóa, Tuần/Triệt, đại vận, lưu niên |
| `canon.py` | Fact families đã đóng băng; `star_position_facts`, `palace_mapping_facts` |
| `relations.py` | Hình học thuần: 8 mã quan hệ + precedence. **Không sinh nghĩa** |
| `foundation.py` | Âm Dương, Mệnh–Cục, Tràng Sinh stage |
| `pattern_engine_v2.py`, `patterns.py` | PatternMatch, PalaceState |
| `period_context.py`, `provenance.py` | PeriodRef, mức dữ liệu của một năm |
| `claims.CLASS_FACT` | Lớp claim tương ứng |

Ranh giới được **cưỡng chế**, không chỉ mô tả: `canon.py` raise `GeometryLeak` nếu một
`star_position` / `branch_relation` fact mang tên cung — hình học nói *chi*, việc chi đó tên gì là một
`palace_mapping` fact khác.

### Layer 2 — KNOWLEDGE

| Module | Chứa gì | Số đo hôm nay |
| ------ | ------- | ------------- |
| `product_interpretation.RULES` | Premise do product duyệt | **63**, tất cả `ACTIVE`, tất cả publishable |
| `interpretation.RULES` | Premise khoá theo ấn bản | 14 — 4 `ACTIVE`, 4 `SOURCE_PENDING`, 6 `PRODUCT_DECISION_REQUIRED` |
| `aux_stars.REGISTRY` | Nghĩa 90 phụ tinh | 81 `INTERPRETABLE` (69 phát ngôn), 4 `CONTEXT_ONLY`, 4 `SOURCE_PENDING`, 1 `PRODUCT_DECISION_REQUIRED` |
| `sources.SOURCES` | Provenance | 42 — 4 `VERIFIED`, 3 `PARTIALLY_VERIFIED`, 13 `NEEDS_REVIEW`, 22 `SOURCE_PENDING` |
| `synthesis.RULES` + `licensed_hoa_pairs` | Doctrine causal interaction | cặp hóa có licence |
| `qualification.RULES` | Thành/phá cách | **rỗng, cố ý** |
| `pattern_registry_v2.CONCEPTS` | Cách cục | 18 `ACTIVE`, 2 `SOURCE_PENDING`, còn lại pending/metadata |

`product_interpretation.RULES` theo scope: `STAR_AT_MENH` 14 · `TRANG_SINH_STAGE` 12 ·
`PALACE_DOMAIN` 12 · `THAN_CU` 6 · `MENH_CUC_RELATION` 5 · `YIN_YANG_PROFILE` 4 · `NATAL_TU_HOA` 4 ·
`BRIGHTNESS` 3 · `TUAN_TRIET` 2 · `VO_CHINH_DIEU` 1.

**Đáng chú ý: 63 rule phủ toàn bộ sản phẩm mà không có bảng tổ hợp nào.** Không có 14×12, không có
90×12, không có star×hóa. Đó chính là bằng chứng Layer 3 đang làm việc của nó.

### Layer 3 — REASONING

| Module | Phép suy luận | Có cần per-pair rule không |
| ------ | ------------- | -------------------------- |
| `domain_projection.py` | Chiếu một nghĩa đã duyệt vào vựng của một trục sống (5 trục) | **Không** — `PROJECTION` khoá theo *câu nguồn*, không theo cặp (sao, cung) |
| `synthesis_roles.py` | Gán semantic role; **dựng lại `DOMAIN_CORE`** cho cung không phải Mệnh | **Không** — dùng lại đúng rule đã duyệt |
| `product_synthesis.py` | Gộp firing thành `TopicInterpretation`; `OPPOSED_DIMENSIONS` (5 cặp đóng) | **Không** |
| `deep_interpretation.py` | 7 quan hệ giữa hai nghĩa đã có | **Không** — điều kiện là *chart đã khai cả hai vế* |
| `architecture_synthesis.py` | Tổng hợp theo trục hình học | **Không** |
| `causal_guard.py` | Phân loại COMPOSITIONAL vs CAUSAL_MODIFICATION | causal **có**, compositional **không** |

### Layer 4 — PRESENTATION

`composition.py`, `render.py`, `cards.py`, `palace_mechanism.py`, `topic_narrative.py`,
`user_reading.py`, `user_pdf.py`, `llm.py`.

Không tự tạo nghĩa, và điều đó được **cưỡng chế cấu trúc** chứ không nhờ prompt:

* mọi khẳng định kỹ thuật phải mang `[[CLAIM:...]]`; token lạ → `UnknownClaimToken`, fail cứng;
* `composition.INTERPRETATION_RULES`, `SYNTHESIS_RULES`, `CROSS_LAYER_SYNTHESIS_RULES`,
  `EVENT_PREDICTION_RULES`, `PERIOD_PATTERN_RULES` — **tất cả rỗng**, nên một section không được tự
  tạo claim;
* `render.validate()` fail build khi một block kết luận mà chưa nêu tiền đề
  (`VIOLATION_CONCLUSION_WITHOUT_PREMISE`); `render.repair()` **gỡ** khẳng định không có căn cứ và
  không bao giờ *bịa* tiền đề;
* `palace_mechanism` chỉ phát ra ba loại dòng: text đã duyệt (đã chiếu), template đã khai, hoặc nhãn
  dữ kiện;
* `llm.py` mang quy tắc tối thượng *"KHÔNG TỰ AN SAO LẠI… lá số là NGUỒN SỰ THẬT DUY NHẤT"*.

---

## 2. Những reasoning operation Layer 3 đã có

Đối chiếu từng phép câu hỏi liệt kê:

| Phép được yêu cầu | Đã có ở đâu | Điều kiện nổ |
| ----------------- | ----------- | ------------ |
| domain-project một nghĩa vào cung/domain | `domain_projection` 3 tầng | không cần rule cặp |
| modifier đổi cách core biểu hiện | `MODIFIER_SCOPES` + `Firing.modifies` | modifier bị **loại** nếu target không nổ |
| REINFORCES | `deep_interpretation` `_relations` | ≥2 rule **khác nhau** cùng khai một dimension |
| PARALLEL_EFFECT | nt. | hai core role, không trùng dimension, không đối lập |
| TENSION / LIMITS | nt. | chart khai **cả hai** vế của một cặp trong `OPPOSED_DIMENSIONS` |
| CONDITIONS_EXPRESSION / CHANGES_EXPRESSION | nt. | modifier cùng cung với firing thực chất |
| architecture synthesis | `architecture_synthesis` | theme lấy từ `DIMENSION_THEME`, khoá bởi dimension một rule đã khai |
| "khi vận hành thuận / khi mất cân bằng" | `TPL_TWO_SIDED`, `TPL_CONDITION_*` | lấy từ `positive_expression_vi` / `risk_expression_vi` đã duyệt |

Cả bảy quan hệ của `deep_interpretation` được `causal_guard.DEEP_RELATION_CLASS` xếp
`CLASS_COMPOSITIONAL` — **không cái nào** cần doctrine. Và mỗi record mang `supporting_rule_ids` +
`supporting_claim_ids`, nên "câu này từ đâu ra" luôn trả lời được.

---

## 3. Tám ca A–H

| Ca | Câu hỏi | Kết luận |
| -- | ------- | -------- |
| **A** | Star × palace có cần doctrine 14×12 không? | **Không, và đã chạy.** `synthesis_roles.domain_core_firings` dựng lại đúng rule `PR_STAR_AT_MENH_*` làm `DOMAIN_CORE` của **bất kỳ** cung nào, rồi `domain_projection` chiếu vào trục. Đã nối vào `deep_interpretation` (2 chỗ), `product_synthesis` (3), `topic_narrative` (1). **0 rule `STAR_AT_<cung khác>` tồn tại.** |
| **B** | Aux star × domain có cần 90×12 không? | **Không.** Nghĩa viết một lần ở giọng placeholder rồi chiếu qua 12 cung / 5 trục. |
| **C** | Core × Tràng Sinh có cần pairwise không? | **Không.** 12 rule stage, nổ **một lần mỗi cung**, topic do cung quyết định (`PALACE_SCOPED_SCOPES`). |
| **D** | Core × brightness | **Cơ chế đúng, phạm vi sai.** Xem §5 — đây là khiếm khuyết thứ hai. |
| **E** | Core × Tứ Hóa có cần pairwise không? | **Không.** 4 rule hóa, nổ theo **cung mà hóa rơi vào**, không phải 14×4. Chỉ mệnh đề *causal* giữa hai hóa mới cần `licensed_hoa_pairs`. |
| **F** | Tuần/Triệt × core | **Đúng cả hai vế.** `PR_TUAN_v1`/`PR_TRIET_v1` nổ như modifier `modifies=PR_PALACE_*`; còn "Triệt giải Kỵ / phá cách" bị `causal_guard` từ chối và `FR_TUAN_TRIET_INTERPRETATION_v1.0` giữ `SOURCE_PENDING`. |
| **G** | Geometry có tự sinh nghĩa không? | **Không.** `relations.py` chỉ trả **mã**; `canon.GeometryLeak` chặn fact hình học mang tên cung; `deep_interpretation` đòi *firing*, không đọc mã hình học. |
| **H** | Architecture có suy nghĩa từ tên bộ sao không? | **Không, và bị cấm bằng chữ.** `architecture_synthesis.py:42-50`: *"**A STAR_FAMILY name licenses nothing.** Tử Phủ Vũ Tướng = quản trị, Sát Phá Tham = biến động: both are doctrine, neither is in this ruleset"* — đúng hai ví dụ câu hỏi nêu. |

---

## 4. Khiếm khuyết 1 — `state_vi` phát ra một fact sai (ĐÃ SỬA)

### Triệu chứng

`product_interpretation.Firing.state_vi` hard-code:

```python
if self.scope == SCOPE_STAR_AT_MENH:
    return f"{self.subject_vi} thủ Mệnh."
```

Nó **không đọc `self.palace`**. Nhưng `domain_core_firings` dựng firing đúng scope đó với
`palace=<cung khác>`. Kết quả, đo trên lá số 12/5/1985 10h nam:

```
palace=Huynh Đệ    state_vi='Tham Lang thủ Mệnh.'
palace=Phu Thê     state_vi='Thái Âm thủ Mệnh.'
palace=Tài Bạch    state_vi='Thiên Cơ thủ Mệnh.'
palace=Quan Lộc    state_vi='Thiên Đồng thủ Mệnh.'
palace=Điền Trạch  state_vi='Thất Sát thủ Mệnh.'
…  13/13 rebuilt core đều nói "thủ Mệnh"
```

Trên lá số đó Mệnh là **Cự Môn**. Mọi dòng trên đều là mệnh đề Layer 1 **sai**.

Đây là đúng loại lỗi câu hỏi §6 hỏi tới, nhưng nghiêm hơn một bậc: không phải Layer 4 *thêm nghĩa*,
mà là Layer 3 phát ra một **dữ kiện mâu thuẫn với lá số**.

### Nó chưa tới người đọc — và đó là lý do phải sửa ngay

`state_vi` chỉ có hai người dùng: `claims.py:1748` và `Firing.to_dict()["stateVi"]`.
`claims.py:1746` lặp trên `product_interpretation.evaluate(chart)`, mà `evaluate` **chỉ** nổ scope này
ở Mệnh — nên claim an toàn. `Firing.to_dict()` hiện không được gọi trên firing dựng lại.

Nghĩa là câu sai **đã được dựng sẵn và chỉ cách người đọc đúng một caller**. Sửa ở đây rẻ; sửa sau
khi nó đã in ra thì không.

### Sửa

Đọc `self.palace`, dùng lại đúng lối nói đã có trong repo (`claims.py:1610`: `"… tại cung {place}"`),
không phát minh vựng mới:

```python
if self.scope == SCOPE_STAR_AT_MENH:
    if self.palace and self.palace != "Mệnh":
        return f"{self.subject_vi} tại cung {self.palace}."
    return f"{self.subject_vi} thủ Mệnh."
```

### Kiểm chứng

| Kiểm | Kết quả |
| ---- | ------- |
| rebuilt core còn nói "thủ Mệnh" (3 lá số) | **0 / 38** |
| `evaluate()` có firing `STAR_AT_MENH` ngoài Mệnh | **0** (bất biến giữ nguyên) |
| fingerprint claim product trước/sau, 3 lá số | **giống hệt** (`10ecc80…`, `aac7d19…`, `0a5f864…`) |

Bốn bộ kiểm hiện có đều xanh: `check_fate_reader_causal_guard` 39/39 ·
`check_fate_reader_deep_interpretation` 27/27 · `check_fate_reader_aux_stars` PASS ·
`check_fate_reader_synthesis_priority` 26/26.

---

## 5. Khiếm khuyết 2 — ca D: brightness chỉ nổ ở Mệnh (**DỪNG CHỜ REVIEW**)

### Đo được

Trên lá số 12/5/1985 10h nam, **cả 14 chính tinh cư trú đều có độ sáng** ở cung của nó:

```
Mệnh       Cự Môn      Đắc  → STRONG        Quan Lộc   Thiên Đồng  Miếu → STRONG
Huynh Đệ   Tham Lang   Miếu → STRONG        Điền Trạch Thất Sát    Miếu → STRONG
Phu Thê    Thái Âm     Vượng→ STRONG        Tài Bạch   Thiên Cơ    Hãm  → WEAK
…
```

Nhưng `evaluate()` chỉ phát ra **một** firing brightness:

```
palace='Mệnh' subject='Cự Môn (Đắc)' modifies='PR_STAR_AT_MENH_CU_MON_v1'
```

Và `firings_for_palace` ở cung khác **không có** brightness:

```
Quan Lộc : scopes=['PALACE_DOMAIN','TRANG_SINH_STAGE']  rebuilt core=Thiên Đồng  BRIGHTNESS? False
Tài Bạch : scopes=['PALACE_DOMAIN','TRANG_SINH_STAGE','TUAN_TRIET']  core=Thiên Cơ  BRIGHTNESS? False
Phu Thê  : scopes=['PALACE_DOMAIN','TRANG_SINH_STAGE']  core=Thái Âm   BRIGHTNESS? False
```

### Vì sao đây là "bị block sai" chứ không phải thiếu Knowledge

Cả ba tiền đề đều **đã có và đã được duyệt**:

1. **Fact** — `star["bright"]` có ở mọi cung (bảng `VI_THAI_THU_LANG_v1.0` đã ghim nguồn).
2. **Knowledge** — `PR_BRIGHTNESS_{STRONG,NEUTRAL,WEAK}_v1`, cả ba `ACTIVE`, phát biểu **tổng quát**
   về mức sáng, không nói gì riêng về Mệnh.
3. **Knowledge** — nghĩa nguyên tử của sao, đã được Layer 3 chiếu sang cung khác (ca A).

Vật cản là **cấu trúc vòng lặp**, không phải nguồn: firing brightness được phát ra bên trong nhánh
"chính tinh tại Mệnh" của `evaluate` (`product_interpretation.py:1702-1712`), gắn `modifies=` vào
firing `PR_STAR_AT_MENH_*` của Mệnh. `domain_core_firings` dựng lại **core** cho cung khác nhưng
không dựng lại **modifier** của nó.

Đúng như ca D phát biểu: *"Khi positional-strength premise tồn tại, Layer 3 được reasoning quality of
expression. Không cần source cho nguyên câu synthesis."* Hiện Layer 3 đang **không** được quyền đó ở
13/14 cung.

### Sửa tối thiểu đề nghị (chưa làm)

Đối xứng với cơ chế đã được duyệt cho core, và **không** đụng `evaluate()`:

* thêm một hàm anh em của `domain_core_firings` trong `synthesis_roles.py` dựng lại firing
  `PR_BRIGHTNESS_<band>_v1` cho mỗi rebuilt core, với `modifies=<rule_id của core đó>`;
* phát nó ra từ **`bind_domain_cores`** — chỗ module tự nhận là nơi duy nhất được bind, *"it happens
  here rather than in each consumer, because two consumers rebuilding it separately is how the two
  layers came to disagree in the first place"* — và cho `product_synthesis.palace_firings` đi qua
  cùng đường đó, thay vì gọi thẳng `domain_core_firings` như hiện nay;
* modifier vẫn chịu luật cũ: `MODIFIER_SCOPES`, chỉ vào được qua `modifies=`, bị loại nếu target
  không nổ, không bao giờ dẫn dắt.

**Không thêm Knowledge**: vẫn đúng ba rule brightness đang chạy, vẫn `PRODUCT_POLICY`, vẫn
`note="No numeric scoring (§25). Miếu is not 'a good person'; Hãm is not 'failure'."`

### Vì sao dừng lại

Sửa này **làm app nói thêm** — thêm một dòng modifier ở 13 cung mỗi lá số. Yêu cầu nói rõ *"Mục tiêu
không phải làm app nói nhiều hơn"*, và nó chạm hai thứ cần cân nhắc trước:

* nó thay đổi nội dung người đọc thấy ở mọi lá số, không phải một sửa lỗi vô hình;
* nó cần đi qua `bind_domain_cores` cho cả hai consumer, nếu không sẽ tái lập đúng cái bug "hai
  consumer dựng lại riêng" mà module đó được viết ra để chặn.

Cả hai đều là quyết định sản phẩm, nên chúng dừng ở đây.

---

## 6. Có chỗ nào Layer 3 đang tạo Knowledge mới không?

**Không tìm thấy chỗ nào.** Đã kiểm đúng những lối mà một hệ như thế này thường rò:

| Lối rò khả dĩ | Trạng thái |
| ------------- | ---------- |
| Suy nghĩa từ tên bộ sao | Bị cấm bằng chữ, `architecture_synthesis.py:42-50` |
| Suy nghĩa từ hình học đơn thuần | `relations.py` chỉ trả mã; `GeometryLeak` chặn ở tầng fact |
| Quan hệ causal đội lốt compositional | `causal_guard` phủ **toàn bộ** `star_traits.CATALOG` (110 mục) + 4 hóa, 8 họ động từ |
| Modifier tự đứng thành luận điểm | `firings_for_topic` loại modifier có target không nổ; `modifier_only_relation` bắt ca "hai modifier không core" |
| Cách cục / thành-phá | `qualification.RULES` rỗng |
| Kết luận cross-layer | `MIXED_LAYER_SYNTHESIS = DENY` |
| Layer 4 tự viết | claim token + `render.validate` + 5 registry rỗng |

Khiếm khuyết §4 là ngoại lệ duy nhất, và nó **không** phải tạo Knowledge — nó phát ra một **fact
sai**. Khác loại, và đã sửa.

---

## 7. BEFORE / AFTER reasoning trace

### Trace 1 — Thất Sát tại Điền Trạch (khiếm khuyết §4, đã sửa)

```
Layer 1  fact      : Thất Sát cư Điền Trạch (chi Mùi), độ sáng Miếu
Layer 2  premise   : PR_STAR_AT_MENH_THAT_SAT_v1 (PRODUCT_INTERPRETATION, ACTIVE)
                     "Thiên về quyết liệt và tự lập; cần giữ sức và chấp nhận trợ lực."
Layer 3  rebuild   : synthesis_roles.domain_core_firings → DOMAIN_CORE của Điền Trạch
Layer 3  project   : domain_projection → trục PROPERTY

BEFORE   state_vi  : "Thất Sát thủ Mệnh."        ← SAI: Mệnh là Cự Môn
AFTER    state_vi  : "Thất Sát tại cung Điền Trạch."   ← đúng lá số

  claim text / claim id / semanticSnapshotId : KHÔNG ĐỔI (evaluate() không nổ scope này ngoài Mệnh)
```

### Trace 2 — Triệt tại Tài Bạch (đã đúng, không đổi)

```
Layer 1  fact      : Triệt án ngữ cung Tài Bạch   [FR_TRIET_PLACEMENT_v1.0 → provenance LOCKED]
Layer 2  premise   : PR_PALACE_TAI_BACH_v1   (PRODUCT_POLICY)
Layer 2  premise   : PR_TRIET_v1 — "yếu tố điều chỉnh cách biểu hiện"  (PRODUCT_POLICY)
Layer 3  compose   : CONDITIONS_EXPRESSION  → causal_guard: CLASS_COMPOSITIONAL, không cần rule cặp
Layer 4  render    : TPL_MODIFIER_ON_CORE, mọi khẳng định mang claim token

REFUSED  : "Triệt phá cách Tài Bạch" / "Triệt giải Hóa Kỵ"
           → CLASS_CAUSAL_MODIFICATION, không có licensed pair
           → và FR_TUAN_TRIET_INTERPRETATION_v1.0 vẫn SOURCE_PENDING
```

### Trace 3 — Thiên Cơ (Hãm) tại Tài Bạch (ca D, chưa sửa)

```
Layer 1  fact      : Thiên Cơ cư Tài Bạch, bright='Hãm' → band WEAK      ✓ CÓ
Layer 2  premise   : PR_STAR_AT_MENH_THIEN_CO_v1                          ✓ ACTIVE
Layer 2  premise   : PR_BRIGHTNESS_WEAK_v1                                ✓ ACTIVE
Layer 3  core      : dựng lại làm DOMAIN_CORE của Tài Bạch                ✓ CÓ
Layer 3  modifier  : brightness gắn vào core đó                            ✗ KHÔNG NỔ

NOW    : Tài Bạch đọc nghĩa Thiên Cơ, không có sắc thái "Hãm"
WOULD  : "… ở mức sáng này thiên hướng biểu hiện với nhiều ma sát hơn; cần thêm điều kiện"
         (đúng ba rule brightness đang chạy, không thêm chữ Tử Vi nào)
STATUS : dừng chờ review — sửa này làm app nói thêm ở 13 cung
```

---

## 8. Semantic / canonical drift

**Bằng không.**

| Hạng mục | Trước | Sau |
| -------- | ----- | --- |
| Số claim product (3 lá số) | 31 / 31 / 33 | 31 / 31 / 33 |
| sha1 của `claim_id|text_vi` đã sắp xếp | `10ecc80…` `aac7d19…` `0a5f864…` | **giống hệt** |
| `evaluate()` firing `STAR_AT_MENH` ngoài Mệnh | 0 | 0 |
| Registry, rule, ngưỡng, doctrine, canonical table | — | **không đụng** |

Lý do drift bằng không là một bất biến, không phải may mắn: `evaluate()` chỉ nổ
`SCOPE_STAR_AT_MENH` ở Mệnh, nên với **mọi** firing tới được `claims.py`, `self.palace == "Mệnh"` và
nhánh mới không bao giờ chạy. Firing dựng lại thì cố ý không vào `evaluate` — chính docstring của
`domain_core_firings` nói vậy: *"it never enters product_interpretation.evaluate, so the canonical
activation record, semanticSnapshotId and provenanceHash are untouched."*

---

## 9. Knowledge gap còn lại — Layer 3 không thể và không được phép tự lấp

| Gap | Vì sao Layer 3 phải im |
| --- | ---------------------- |
| **Miếu/hãm của phụ tinh** | Không có **fact**. `tuvi._BRIGHTNESS` chỉ có 14 chính tinh; `_brightness()` trả `""` cho phụ tinh, *"There is no fallback"*. Cần một canonical table — ngoài phạm vi task này. Hệ quả hiện tại là **over-claim**, xem `docs/publication_policy_audit.md` §6.1 |
| **Tuần/Triệt làm gì** (giải, phá, làm yếu) | Causal doctrine. Vị trí không cấp phép cho tác động |
| **Thành / phá cách** | `qualification.RULES` rỗng; sẽ là fortune score |
| **Dự báo sự kiện, verdict đại vận/lưu niên** | Safety boundary |
| **`MA_DAU_DOI_KIEM_VIETNAMESE`** | Ba cách đọc cho ba tập khớp — premise xung đột |
| **`SAT_PHA_THAM_HOI_MENH`** | Chỉ có ở nguồn hạng ba |
| **Nghĩa của bộ sao** (Tử Phủ Vũ Tướng, Sát Phá Tham) | Layer 2 chưa có mệnh đề; tên bộ không cấp phép gì |
| **Relevance engine** | Hai bộ sao đang `DIAGNOSTIC_ONLY` vì đúng với **mọi** lá số — vấn đề relevance, không phải nguồn |

Mỗi dòng trên đều là *premise* thiếu, không phải *inference* bị cấm. Đó đúng là lằn ranh câu hỏi đặt
ra: **Knowledge chịu trách nhiệm về Tử Vi; Reasoning chịu trách nhiệm suy nghĩ.**

---

## 10. Tóm tắt một trang

* **Không xây architecture mới.** Bốn tầng đã tồn tại, đã tách, và ranh giới được cưỡng chế bằng code
  (`GeometryLeak`, claim token, registry rỗng, `causal_guard`) chứ không bằng quy ước.
* **Layer 3 đã có đủ quyền câu hỏi mô tả**, và 63 rule phủ toàn sản phẩm mà **không** có bảng tổ hợp
  nào — không 14×12, không 90×12, không star×hóa.
* **Bảy ca trong tám (A, B, C, E, F, G, H) đã đúng sẵn.** Ca H bị cấm bằng đúng hai ví dụ câu hỏi nêu.
* **Không có chỗ nào Layer 3 tạo astrology premise mới.**
* **Đã sửa:** `state_vi` phát ra fact sai "… thủ Mệnh" cho sao ở cung khác — 38/38 trên ba lá số, nay
  0. Latent, chưa tới người đọc, nhưng chỉ cách một caller. **Drift = 0**, chứng minh bằng fingerprint.
* **Dừng chờ review:** ca **D** — brightness chỉ nổ 1/14 cung dù fact và meaning đều có sẵn. Sửa được
  bằng đúng cơ chế đã duyệt cho core, không thêm Knowledge, nhưng **làm app nói thêm** ở 13 cung nên
  cần quyết định của sản phẩm.
