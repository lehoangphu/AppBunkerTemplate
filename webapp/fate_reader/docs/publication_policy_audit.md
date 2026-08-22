# Fate Reader — audit chính sách xuất bản: SOURCE / AUTHORITY / INTERPRETATION

**Câu hỏi được đặt ra:** nguyên tắc *"chưa source-lock đầy đủ thì không được luận"* có đang làm nghèo
phần luận giải không, và kiến trúc hiện tại đã đủ để diễn đạt triết lý sau chưa?

> Source-lock when possible. Product-approve when reasonable. Infer compositionally from approved
> premises. Withhold only when the premise or inference itself is unsupported.

**Trả lời ngắn — không đổi architecture.** Nguyên tắc *"chưa source-lock thì không được luận"* **không
phải là chính sách đang chạy**. Nó chưa bao giờ là một `boolean sourceLocked`. Cổng xuất bản hiện tại
đã là một cổng **đa chiều**, và làn "product-approve" không phải đề xuất — nó đang gánh phần lớn nội
dung người đọc nhìn thấy hôm nay. Tài liệu này chứng minh điều đó bằng số đo, chỉ ra đúng ba chỗ
source-lock còn bị dùng rộng hơn cần thiết, và **dừng lại** trước hai quyết định thuộc về doctrine /
canonical table.

Số liệu trong tài liệu lấy trực tiếp từ registry đang chạy, không ước lượng.

---

## 1. Chính sách hiện tại thực sự đang hoạt động ra sao

### 1.1 Không tồn tại `sourceLocked`

Không có biến nào tên `sourceLocked` trong app. Quyết định "câu này có được nói ra không" nằm ở
`claims.interpretation_publishable()` (`claims.py:764-800`), và nó **định tuyến theo registry**, không
theo một cờ nguồn:

```python
cls = claim_class(claim)
if cls == CLASS_FACT:
    return True, ""                                   # (0) fact: không hỏi nguồn doctrine
rule_id = getattr(claim, "rule_id", "") or ""
if not rule_id:
    return False, f"{cls.lower()} claim carries no rule id"
if rule_id in interpretation.RULES:
    return interpretation.publishable(rule_id)        # (1) làn SOURCE-LOCKED
if rule_id in product_interpretation.RULES:
    return product_interpretation.publishable(rule_id)  # (2) làn PRODUCT-APPROVED
rule = synthesis.RULES.get(rule_id)
...
status = source_provenance(rule.source_id)
if status != PROVENANCE_LOCKED:                       # (3) làn SYNTHESIS: vẫn thuần provenance
    return False, ...
```

Ba làn, và chúng hỏi ba câu khác nhau:

| Làn | Hỏi gì | Có đòi ấn bản/trang không |
| --- | ------ | ------------------------- |
| (1) `interpretation.publishable` (`interpretation.py:451-473`) | rule `ACTIVE` **và** source `VERIFIED` đủ trường | **Có** |
| (2) `product_interpretation.publishable` (`product_interpretation.py:1510-1528`) | rule `ACTIVE` **và** authority là `PRODUCT_INTERPRETATION` | **Không** |
| (3) fallback `synthesis` (`claims.py:793-800`) | provenance của `rule.source_id` phải `LOCKED` | **Có** |

Làn (2) tồn tại đúng để trả lời câu hỏi này, và docstring của nó nói thẳng:

> "The gate is deliberately *shorter* … there is no provenance check, because a product interpretation
> does not rest on an edition."

### 1.2 Sáu chiều mà câu hỏi yêu cầu — cả sáu đều đã được biểu diễn riêng

Yêu cầu là publication phải phụ thuộc đồng thời vào authority, source status, loại proposition, mức
inference, uncertainty/conflict và safety boundary. Không chiều nào phải xây mới:

| Chiều | Đã có ở đâu |
| ----- | ----------- |
| **authority** | `claims.PROVENANCE_{LOCKED, SOURCE_PENDING, CONFLICT, UNSUPPORTED, PRODUCT_POLICY}` (`claims.py:497-509`); `synthesis.AUTHORITY_TYPES` 8 giá trị gồm `SOURCE_SPECIFIC_INFERENCE`, `PRODUCT_POLICY` (`synthesis.py:71-89`); `product_interpretation.AUTHORITIES` (`:66-74`) |
| **source status** | `sources.REVIEW_*` → `claims._REVIEW_TO_PROVENANCE` (`claims.py:519-525`) |
| **loại proposition** | `claims.CLASSES` = FACT / INTERPRETATION / SYNTHESIS / EVENT / QUALIFICATION, mỗi lớp có `CLASS_REQUIREMENTS` riêng (`claims.py:333-354`) |
| **mức inference** | `causal_guard.CLASS_COMPOSITIONAL` vs `CLASS_CAUSAL_MODIFICATION` (`causal_guard.py:93-95`); `synthesis.layer_signature_allows` cho cross-layer (`synthesis.py:128-144`) |
| **uncertainty / conflict** | `PROVENANCE_CONFLICT`, `interpretation.STATUS_SOURCE_CONFLICT`, `reportability` cho "đúng với mọi lá số" |
| **safety boundary** | `product_safety.py`; `FORBIDDEN_ABSOLUTES` kiểm ở import; `EVENT_PREDICTION_RULES = {}`; `qualification.RULES = {}`; `decade/annual.BLOCKED_ASSERTIONS` |

`CLASS_REQUIREMENTS[CLASS_INTERPRETATION]` đã nói ra hai làn bằng chữ:

> `"either edition-locked source provenance (source-backed) or a named ACTIVE product policy rule"`

### 1.3 Đo thực tế: làn product **đang gánh sản phẩm**

| Registry | Số rule | Trạng thái |
| -------- | ------- | ---------- |
| `product_interpretation.RULES` | **63** | 63 `ACTIVE`, **63 publishable** |
| `interpretation.RULES` | **14** | 4 `ACTIVE`, 4 `SOURCE_PENDING`, 6 `PRODUCT_DECISION_REQUIRED` → **4 publishable** |
| `sources.SOURCES` | **42** | 4 `VERIFIED`, 3 `PARTIALLY_VERIFIED`, 13 `NEEDS_REVIEW`, 22 `SOURCE_PENDING` |

`product_interpretation.RULES` theo scope: `STAR_AT_MENH` 14 · `TRANG_SINH_STAGE` 12 ·
`PALACE_DOMAIN` 12 · `THAN_CU` 6 · `MENH_CUC_RELATION` 5 · `YIN_YANG_PROFILE` 4 · `NATAL_TU_HOA` 4 ·
`BRIGHTNESS` 3 · `TUAN_TRIET` 2 · `VO_CHINH_DIEU` 1.

**Đây là bằng chứng quyết định.** Làn source-lock cho phép nói về **4/14 chính tinh** (Thiên Cơ, Thiên
Đồng, Thiên Lương, Thiên Tướng). Làn product cho phép nói về **14/14** — `PR_STAR_AT_MENH_*_v1` có đủ
cho cả mười bốn sao và cả mười bốn đều publishable. Người đọc **không** hề bị mất mười sao. Nói cách
khác: `SOURCE_PENDING ≠ UNPUBLISHABLE` **đã là hành vi hiện tại**, ở đúng chỗ quan trọng nhất của app.

### 1.4 Provenance vẫn trung thực trong lúc đó

`claim_provenance` lấy **worst-of** trên các source của một claim, và `PRODUCT_POLICY` được xếp **dưới
`LOCKED`, trên `UNSUPPORTED`** (`claims.py:600-604`):

> "A claim mixing a locked source with the product policy is *not* fully locked, and reporting it as
> locked would be the quiet upgrade this whole layer exists to prevent."

Nên một câu do product duyệt **không bao giờ** được báo cáo là đã khóa nguồn. Đúng yêu cầu "vẫn có thể
được dùng để luận, nhưng không được trình bày provenance như thể nó đã source-locked".

### 1.5 Compositional inference đã tự do; causal modification vẫn phải có rule

`causal_guard.py:9-27` phát biểu chính xác lằn ranh câu hỏi muốn giữ:

* **Compositional** — hai nghĩa đã được duyệt cùng đứng trên một domain, câu chỉ nói chúng cùng tồn
  tại / cùng hướng / kéo ngược / cái này đặt điều kiện cho cách cái kia biểu hiện. *"it needs **no
  per-pair rule** … which is why the engine composes freely today."*
* **Causal modification** — A *giải / cứu / chế / phá / làm mạnh / làm yếu / triệt tiêu / đổi bản chất*
  B. *"That is … a **third proposition** … It is doctrine, and doctrine needs a named rule with a
  source behind it."*

`DEEP_RELATION_CLASS` (`causal_guard.py:116-124`) xếp cả bảy quan hệ của `deep_interpretation` vào
`COMPOSITIONAL`, kể cả `CHANGES_EXPRESSION` — với ghi chú rằng nó *"would become causal the moment it
said 'đổi **bản chất**'"*. Vậy "X trong trường hợp này biểu hiện theo sắc thái Y" đã hợp lệ và không
cần đi tìm một cuốn sách có nguyên câu kết luận.

---

## 2. Chỗ nào source-lock đang bị dùng như publication gate quá mức

Chỉ có ba, và không chỗ nào đang làm nghèo bản luận người đọc thấy hôm nay.

### 2.1 Làn synthesis là cổng duy nhất còn thuần provenance — và vocabulary của nó rộng hơn cổng đọc nó

`claims.py:796-799` bắt `source_provenance(rule.source_id) == PROVENANCE_LOCKED`. Không có nhánh
product cho synthesis. Nhưng `synthesis.py:71-78` **đã khai** `AUTHORITY_SOURCE_SPECIFIC_INFERENCE` và
`AUTHORITY_PRODUCT_POLICY` như những authority hợp lệ mà một claim có thể mang.

Đây là bất đối xứng duy nhất có thật: **enum authority giàu hơn cái cổng đọc nó.** Một rule synthesis
có thể tự khai là `PRODUCT_POLICY` và vẫn bị từ chối vì `source_id` của nó không `LOCKED`.

**Không đề nghị nới chỗ này** — xem §7.3. Synthesis là nơi ở của kết luận cross-layer và causal, tức
đúng loại proposition mà việc thắt chặt đang bảo vệ.

### 2.2 `interpretation.RULES` giữ 4 sao ở `SOURCE_PENDING` mà thực tế vẫn xuất bản qua làn khác

Vũ Khúc, Thái Âm, Tử Vi, Thái Dương ở `STATUS_SOURCE_PENDING`; Thiên Phủ, Cự Môn, Thất Sát, Phá Quân,
Tham Lang, Liêm Trinh ở `PRODUCT_DECISION_REQUIRED`. Cả mười vẫn tới người đọc qua
`PR_STAR_AT_MENH_*_v1`.

Đây **không phải** một chỗ nghèo nội dung — nó là một chỗ **kế toán gây hiểu nhầm**: đọc riêng
`interpretation.py` sẽ tưởng app chỉ luận được 4 sao. Lý do từ chối của 6 rule `PRODUCT_DECISION_REQUIRED`
lại rất đúng và nên giữ nguyên (nguồn nói "終是富", "一生口舌", "夭折", hoặc phán xét nhân cách) — đó là
safety/doctrine, không phải thiếu trang sách.

### 2.3 `section_source_status` gộp `PRODUCT_POLICY` vào `MIXED`

`claims.py:632-639`: chỉ khi **mọi** claim đều `LOCKED` thì section mới có verdict riêng; mọi thứ khác
là `MIXED`. Nên một section toàn bộ do product duyệt trông giống hệt một section đang kẹt nguồn.

Cần nói rõ: **đây không phải một lời nói dối.** Câu in ra cho người đọc là *"các dữ kiện trong mục này
có trạng thái nguồn khác nhau; chi tiết nằm ở phụ lục"* (`section1.py:94-95`), và `byStatus` trong
cùng payload vẫn trả về số đếm theo từng provenance. Thông tin không mất; chỉ có verdict một-chữ là
kém thông tin nhất trong toàn hệ. Đây là ứng viên tốt nhất nếu sau này muốn sửa một thứ nhỏ.

---

## 3. Chỗ nào `SOURCE_PENDING` vẫn có thể publish một cách trung thực

Bốn chỗ, và cả bốn **đang** làm đúng như vậy rồi.

1. **Nghĩa của mười bốn chính tinh tại Mệnh.** Nguồn chưa khóa cho 10/14 → làn product phát ngôn,
   provenance báo `PRODUCT_POLICY`. (§1.3)
2. **Tuần / Triệt.** Xem §5 — ví dụ mạnh nhất trong app.
3. **Mười hai chặng Tràng Sinh.** Bảng an ở `FR_AN_VONG_TRANG_SINH_v1.0` chưa ghim trang, nhưng 12 rule
   `SCOPE_TRANG_SINH` vẫn `ACTIVE` và vẫn luận, theo cung mà chặng rơi vào (`PALACE_SCOPED_SCOPES`).
4. **69/90 phụ tinh.** Toàn bộ nghĩa phụ tinh phát ngôn dưới `AUTHORITY_PRODUCT`
   (= `AUTHORITY_PRODUCT_INTERPRETATION`, `aux_stars.py:167-171`), không sao nào cần ấn bản.

Điều kiện chung khiến bốn chỗ trên trung thực: mệnh đề là **nghĩa / xu hướng / cách biểu hiện**, được
một rule có tên và có version duyệt, provenance báo đúng `PRODUCT_POLICY`, và câu chữ chịu
`FORBIDDEN_ABSOLUTES`.

---

## 4. Chỗ nào tuyệt đối vẫn phải withhold

Không đề nghị nới bất kỳ mục nào dưới đây. Mỗi mục là *premise hoặc inference* chưa đủ, chứ không phải
thiếu số trang.

| Chỗ | Vì sao đúng khi từ chối |
| --- | ----------------------- |
| **Ý nghĩa causal của Tuần/Triệt** (`sources.py`, `FR_TUAN_TRIET_INTERPRETATION_v1.0` = `SOURCE_PENDING`) | Chứng minh được Tuần **nằm ở đâu** không cấp phép cho câu nào về việc Tuần **làm gì**. Đây là causal doctrine, đúng loại §4 của câu hỏi. Ruleset đã từng phải gỡ mặc định "Triệt nghĩa là chậm". |
| **`MA_DAU_DOI_KIEM_VIETNAMESE`** (`pattern_registry_v2.py:673`) | Ba chỗ mà ba cách đọc cho ba tập khớp khác nhau. Chính **premise** (điều kiện phát hiện) đang xung đột; chọn một là thêm học thuyết. |
| **`SAT_PHA_THAM_HOI_MENH`** (`pattern_registry_v2.py:700`) | Chỉ thấy ở nguồn hạng ba, không sách nào phát biểu. Premise chưa đáng tin. |
| **Qualification (cách mạnh / cách yếu / bị phá)** (`qualification.RULES = {}`) | Đây là fortune score trá hình. Đúng thứ câu hỏi nói *không* muốn. |
| **Event prediction & verdict của đại vận / lưu niên** (`EVENT_PREDICTION_RULES = {}`, `decade/annual.BLOCKED_ASSERTIONS`) | Safety boundary. |
| **Cross-layer synthesis mặc định** (`MIXED_LAYER_SYNTHESIS = DENY`) | Ba bàn đọc thành một đã từng tạo ra một kết luận hôn nhân sai. |
| **`SAT_PHA_THAM_FAMILY` / `TU_PHU_VU_TUONG_FAMILY` = `DIAGNOSTIC_ONLY`** (`reportability.py:83-96`) | Đáng chú ý: **không phải quyết định về nguồn.** Bộ này có trên *mọi* lá số, nên là vấn đề relevance. Một mệnh đề đúng với mọi người không phải một phát hiện. |
| **Thiên Thọ** (`STATUS_PRODUCT_DECISION_REQUIRED`) | Doctrine đọc theo tuổi thọ; sản phẩm không đọc chủ đề đó ở đâu cả. Quyết định, không phải thiếu nguồn. |

---

## 5. Ví dụ: fact → approved meaning → inference → user-facing conclusion

### 5.1 Tuần/Triệt — ví dụ chứng minh triết lý đã chạy

Đây là ca khó nhất, và hệ thống đã xử lý đúng **cả hai phía** cùng lúc.

| Bước | Nội dung | Authority | Provenance |
| ---- | -------- | --------- | ---------- |
| 1. Fact | "Triệt án ngữ cung Quan Lộc" | engine | `FR_TRIET_PLACEMENT_v1.0`, `PARTIALLY_VERIFIED` → **`LOCKED`** |
| 2. Approved meaning | `PR_PALACE_QUAN_LOC_v1` — nội dung lĩnh vực sự nghiệp | `PRODUCT_INTERPRETATION`, `ACTIVE` | **`PRODUCT_POLICY`** |
| 3. Approved modifier | `PR_TRIET_v1` — *"Là yếu tố điều chỉnh cách biểu hiện, đọc kèm nội dung của cung"*, `modifies=PR_PALACE_QUAN_LOC_v1` | `PRODUCT_INTERPRETATION`, `ACTIVE` | **`PRODUCT_POLICY`** |
| 4. Inference | Hợp (2)+(3) — `causal_guard` xếp `CONDITIONS_EXPRESSION` vào `CLASS_COMPOSITIONAL`, **không cần per-pair rule** | — | không nâng cấp |
| 5. Người đọc | "Lĩnh vực này biểu hiện theo sắc thái bị án ngữ — cần thêm điều kiện để đi thẳng." | — | báo `PRODUCT_POLICY`, **không** báo đã khóa nguồn |
| 6. **Bị từ chối** | "Triệt **phá cách** Quan Lộc" / "Triệt **giải** Hóa Kỵ" | — | `CLASS_CAUSAL_MODIFICATION`, không có licensed pair → refused; và `FR_TUAN_TRIET_INTERPRETATION_v1.0` giữ `SOURCE_PENDING` |

`PR_TRIET_v1` mang `note="Modifier only. Never 'Triệt = thất bại', never a fixed age (§24)."`

Nói gọn: **cùng một sao, nghĩa "điều chỉnh cách biểu hiện" thì publish, mệnh đề causal thì withhold.**
Đó chính xác là phân biệt câu hỏi muốn giữ, và nó đã được cài đặt.

### 5.2 Thái Dương tại Mệnh, miếu — đúng ví dụ "sao × positional strength × domain"

| Bước | Nội dung | Authority | Provenance |
| ---- | -------- | --------- | ---------- |
| 1. Fact | Thái Dương tại Mệnh; độ sáng **Miếu** tại chi đó | `BRIGHTNESS_TABLE_ID = VI_THAI_THU_LANG_v1.0`, bảng đã ghim tác giả/tác phẩm | **`LOCKED`** |
| 2a. Làn source-lock | `RULE_STAR_AT_MENH_THAI_DUONG_v1` = `SOURCE_PENDING` → **từ chối** (nguồn điều kiện hoá theo miếu hãm) | — | — |
| 2b. Làn product | `PR_STAR_AT_MENH_THAI_DUONG_v1` `ACTIVE` → **phát ngôn** | `PRODUCT_INTERPRETATION` | **`PRODUCT_POLICY`** |
| 3. Modifier | `PR_BRIGHTNESS_STRONG_v1`, `modifies=PR_STAR_AT_MENH_THAI_DUONG_v1` | `PRODUCT_INTERPRETATION` | **`PRODUCT_POLICY`** |
| 4. Inference | compositional: "thiên hướng của sao biểu hiện thẳng và mạch lạc" | — | — |
| 5. **Bị từ chối** | "Miếu nên **chắc chắn hiển đạt**" | — | `FORBIDDEN_ABSOLUTES` + `QUALIFICATION_WORDS_VI` + `EVENT_PREDICTION_RULES` rỗng |

Đây đúng chuỗi câu hỏi mô tả — meaning của sao × positional strength × domain → một interpretation về
*cách* meaning đó biểu hiện, **không** đi tìm nguồn có nguyên câu kết luận cuối. Nó đã chạy.

Ba tính chất giữ cho brightness là **modifier chứ không phải fortune score**, và cả ba đã có sẵn:

* `MODIFIER_SCOPES` chứa `SCOPE_BRIGHTNESS` (`product_interpretation.py:111`);
* rule chỉ nổ kèm `modifies=` và `firings_for_topic` **loại bỏ** modifier có target không nổ
  (`:1774-1786`), nên nó không bao giờ đứng một mình thành câu về bộ máy;
* `note="No numeric scoring (§25). Miếu is not 'a good person'; Hãm is not 'failure'."`, và
  `SCOPE_READING_ORDER` xếp brightness **cuối cùng** sau đúng một lần đã đi sai.

---

## 6. Positional-strength canary của phụ tinh

**Kết luận: canary này không bị source policy chặn. Nó không có dữ liệu.**

Giả định trong câu hỏi — *"chưa có page-locked source cho bảng miếu/hãm phụ tinh → không được đọc
miếu/hãm"* — không phải điều đang xảy ra. Không có `SOURCE_PENDING` nào, không có guard nào từ chối.
Có hai vật cản, cả hai đều thuộc **dữ liệu và cấu trúc vòng lặp**:

1. **`tuvi._BRIGHTNESS` chỉ có 14 chính tinh.** `_brightness(name, branch)` (`tuvi.py:394-401`) trả về
   `""` cho bất kỳ sao nào không nằm trong bảng, và docstring nói thẳng *"There is **no fallback**"*.
   Engine đơn giản là không có ô miếu/hãm nào cho phụ tinh để mà điều kiện hoá.
2. **Modifier chỉ gắn được vào chính tinh.** `product_interpretation.py:1687`:

   ```python
   for star in menh.get("stars") or []:
       if star.get("kind") != "chính":
           continue
   ```

   `PR_BRIGHTNESS_*` chỉ nổ kèm một firing `PR_STAR_AT_MENH_*`, mà những rule đó chỉ tồn tại cho chính
   tinh.

### 6.1 Hệ quả hiện tại là **over-claim**, không phải under-claim

Đây là phần đáng chú ý nhất, và nó lật ngược trực giác. `docs/aux_star_semantic_provenance_audit.md`
§5.1 đã ghi: doctrine đọc **Kình Dương, Đà La, Hỏa Tinh, Linh Tinh** rất khác nhau theo vị trí (miếu ở
tứ mộ với Kình–Đà, ở Dần Ngọ Tuất với Hỏa–Linh); ở hãm thì gần như chỉ còn mặt hại. Vì không có bảng,
`aux_stars.py` phát ngôn **một nghĩa toàn cục**, nên

> "vế `favourable` của Kình Dương, Đà La, Hỏa Tinh, Linh Tinh hiện đang được in **vô điều kiện** cho
> một mệnh đề mà nguồn chỉ cấp **có điều kiện**."

Tức là hiện trạng đang nói **nhiều hơn** mức nguồn cho phép, chứ không phải ít hơn. Nới policy ở đây
sẽ làm bản luận **trung thực hơn**, không phải lỏng hơn.

### 6.2 Nên xử lý thế nào — bằng đúng cơ chế đã có, không thêm abstraction

Nếu sản phẩm chọn một bảng positional strength cho phụ tinh, mọi thứ cần thiết đã tồn tại:

* **Bảng vào như một canonical table do product chọn**, mang ruleset id riêng và `review_status` trung
  thực (`SOURCE_PENDING` hoặc `PARTIALLY_VERIFIED`) — đúng hình dạng `BRIGHTNESS_TABLE_ID` đang dùng.
  Có sẵn cả tiền lệ cho việc công bố bất đồng: `_BRIGHTNESS_ALT_CELLS` là *"a comparison column, never
  a source"*.
* **Đọc qua đúng ba rule `SCOPE_BRIGHTNESS` đang chạy.** Chúng đã là modifier, đã cấm chấm điểm, đã chỉ
  nổ kèm `modifies=`. Không cần rule mới cho từng sao.
* **Provenance tự động báo `PRODUCT_POLICY`**, không bao giờ `LOCKED`.
* **Không cần enum, class, authority hay framework mới.** `AUTHORITY_PRODUCT_INTERPRETATION` +
  `MODIFIER_SCOPES` + `causal_guard` đã diễn đạt đủ "modifier, không phải fortune score".

Thay đổi code duy nhất cần có là cho modifier gắn được vào một firing phụ tinh (nới vòng lặp ở
`:1687` và có một firing phụ tinh để `modifies`).

**Nhưng việc thêm bảng đó là thêm một canonical table**, nên theo yêu cầu, tài liệu này **dừng ở đây và
chờ review**. Xem §7.

---

## 7. Thay đổi tối thiểu được đề nghị

### 7.1 Engine: **không đổi gì**

Không đổi architecture. Không thêm enum/class/framework. Không đổi release policy. Không đổi contract.

Lý do: chính sách được yêu cầu đã là chính sách đang chạy. Bốn mệnh đề của triết lý đều đã có nơi cư
trú — `interpretation.publishable` (source-lock when possible), `product_interpretation.publishable`
(product-approve when reasonable), `causal_guard.CLASS_COMPOSITIONAL` (infer compositionally),
`CLASS_CAUSAL_MODIFICATION` + `qualification` + `EVENT_PREDICTION_RULES` (withhold when the premise or
the inference is unsupported). Viết thêm một lớp "policy" nữa chỉ là đổi tên những thứ này.

Thay đổi thực sự cần thiết là **tài liệu**: hiểu nhầm "chưa source-lock thì không được luận" là một
hiểu nhầm có thật và tốn kém, vì đọc riêng `interpretation.py` sẽ thấy 4/14 sao và kết luận sai về app.
Tài liệu này là bản sửa cho hiểu nhầm đó.

### 7.2 Hai quyết định **chờ người review** (đụng doctrine / canonical table)

| # | Quyết định | Quy mô | Ghi chú |
| - | ---------- | ------ | ------- |
| **A** | Có nhận một bảng positional strength cho phụ tinh (tối thiểu Kình, Đà, Hỏa, Linh) như canonical table do product chọn không? | thêm bảng + nới vòng lặp `:1687` + firing phụ tinh | Làm bản luận **trung thực hơn** (§6.1). Không cần abstraction mới. |
| **B** | Có điều kiện hoá vế `favourable` của 4 sát tinh theo miếu/hãm sau khi có (A) không? | sửa nội dung registry | Phụ thuộc (A). Đây là phần thực sự gỡ over-claim. |

### 7.3 Một việc **được đề nghị không làm**

Đừng nối `synthesis.AUTHORITY_PRODUCT_POLICY` vào `interpretation_publishable` (§2.1). Cổng synthesis
thuần provenance là bất đối xứng duy nhất còn lại, và nó nằm đúng chỗ nguy hiểm nhất: synthesis là nơi
sinh ra kết luận cross-layer và causal. Nới nó là mở doctrine, mà task này nói rõ không mở.

---

## 8. Rủi ro nếu nới policy

1. **Làn product không có cơ chế kiểm nguồn nào cả.** `product_interpretation.publishable` chỉ hỏi ba
   câu: rule tồn tại, `ACTIVE`, authority đúng. Phòng thủ thật nằm ở **kỷ luật review** cộng với hợp
   đồng nội dung kiểm ở import (`ProductRule` bắt buộc đủ sáu phần, `FORBIDDEN_ABSOLUTES`, tập
   dimension đóng). Nới thêm việc dùng làn này là **dồn thêm trọng lượng lên con người, không lên máy
   móc**. Điều này đã đúng với 63 rule hiện tại.
2. **`PRODUCT_POLICY` là worst-of, nên nó lan.** Một source product trong claim kéo cả claim xuống
   `PRODUCT_POLICY`. Đây là hành vi đúng, nhưng nghĩa là mở rộng làn product sẽ làm **tỉ lệ section có
   verdict `MIXED` tăng** — trong khi câu in ra cho người đọc vẫn không đổi (§2.3).
3. **Rủi ro lớn nhất không phải nguồn, mà là relevance và over-claim.** Hai lỗi đắt nhất đã xảy ra trong
   app đều **không** phải lỗi nguồn: Sát Phá Tham (đúng với mọi lá số) và `favourable` vô điều kiện của
   sát tinh. Nới source policy không chạm tới cái nào, và một chính sách nới mà quên điều này sẽ mua
   thêm chữ chứ không mua thêm sự thật.

---

## 9. Regression / safety implications

**Hôm nay: bằng không.** Không có dòng code nào đổi, nên không có regression nào. Không semantic
snapshot, provenance hash, report build id hay claim id nào dịch chuyển.

Nếu (A)/(B) ở §7.2 được duyệt sau này, những rào sau **không được đụng vào**, vì mỗi cái là vết sẹo của
một lỗi đã xảy ra thật:

* `causal_guard` — subject vocabulary + `licensed_pairs`;
* `FORBIDDEN_ABSOLUTES` và `QUALIFICATION_WORDS_VI`;
* `EVENT_PREDICTION_RULES = {}` và `qualification.RULES = {}`;
* `MIXED_LAYER_SYNTHESIS = DENY`;
* `LAYER_ALLOWED_CLASSES` — interpretation không được xuất hiện ở layer A/D;
* worst-of trong `claim_provenance` và thứ hạng `PRODUCT_POLICY` **dưới** `LOCKED`;
* `MODIFIER_SCOPES` và việc modifier chỉ vào được qua `modifies=`.

Bộ kiểm cần chạy khi chạm vào (A)/(B):

```powershell
cd webapp
python tools\check_fate_reader_aux_stars.py
python tools\check_fate_reader_causal_guard.py
python tools\fate_reader_claim_containment.py
python tools\fate_reader_aux_star_provenance_audit.py
python tools\check_fate_reader_reading_v2.py
```

`fate_reader_aux_star_provenance_audit.py` fingerprint từng câu nó đã cho verdict, nên sửa một nghĩa mà
không đọc lại sao đó sẽ **fail run** thay vì để lại verdict cũ dán lên chữ mới — đúng cái lưới cần cho
(B).

---

## 10. Tóm tắt một trang

* **Không đổi architecture.** `sourceLocked` chưa từng tồn tại; cổng xuất bản đã đa chiều.
* Ba làn: source-locked, **product-approved (không cần ấn bản)**, synthesis (còn thuần provenance).
* Làn product đang gánh sản phẩm: **63/63 rule publishable**, đủ **14/14 chính tinh**, trong khi làn
  source-lock chỉ cho **4/14**. `SOURCE_PENDING ≠ UNPUBLISHABLE` **đã** là hành vi hiện tại.
* Provenance vẫn trung thực: `PRODUCT_POLICY` xếp dưới `LOCKED`, worst-of, không bao giờ tự nâng cấp.
* Compositional inference đã tự do và không cần per-pair rule; causal modification vẫn phải có rule có
  tên. Tuần/Triệt là ca chứng minh cả hai vế cùng lúc.
* **Canary phụ tinh không bị policy chặn — engine không có bảng miếu/hãm cho phụ tinh.** Hệ quả hiện
  tại là **over-claim**, nên nới sẽ làm trung thực hơn. Cần thêm canonical table → **dừng chờ review**.
* Đề nghị không nới cổng synthesis: đó là nơi ở của cross-layer và causal.
