# Fate Reader — Knowledge Coverage Audit

**Ngày:** 2026-08-22 · **Loại:** AUDIT ONLY — không thêm meaning, không thêm source, không sửa
doctrine, không sửa prose, không sửa calculation, không productionize named pattern, không sửa
known domain-projection failure.

Toàn bộ số liệu dưới đây được **đo trực tiếp từ code/registries hiện tại** (import 80 module của
`webapp/fate_reader/`, đếm nội dung registry), không lấy từ danh sách trong đề bài. Phụ tinh
(auxiliary stars) đang được xử lý ở task khác và chỉ được ghi nhận là
`IN_PROGRESS_EXTERNAL_TASK`.

---

## 0. Một câu trả lời trước khi vào bảng

Engine đã đi rất xa ở phần **tính** và phần **từ chối**. Phần **biết nghĩa** thì hẹp hơn nhiều so
với cảm giác mà số lượng module tạo ra, và độ lệch không nằm đều — nó tập trung ở ba chỗ:

1. **14 chính tinh chỉ có nghĩa tại Mệnh, và không có domain projection nào.** 0/84 câu.
2. **Interaction knowledge gần như trống.** Toàn hệ Tử Vi có **6 named rule**, 1 đã
   `DISABLED_PENDING_DOCTRINE`, và trong 5 cái còn lại chỉ **2** thật sự phát ngôn một tương tác.
3. **Qualification registry rỗng tuyệt đối** (`qualification.RULES == []`), trong khi ổ cắm cho nó
   đã dựng đủ 7 loại nguyên liệu và 6 loại hiệu ứng.

Cả ba đều là **MEANING_GAP**, không phải CALCULATION_GAP. Engine tính đủ để luận sâu hơn nhiều so
với những gì nó đang được phép nói.

---

## 1. Knowledge Coverage Matrix — toàn hệ thống

Ký hiệu pipeline: **CALC** = CALCULATED · **BASE** = HAS_BASE_MEANING · **DOM** =
DOMAIN_PROJECTABLE · **SYN** = COMPOSITIONALLY_SYNTHESIZABLE · **CAUS** = HAS_CAUSAL_DOCTRINE
(nếu applicable) · **PER** = PERIOD_READY · **SRC** = provenance status.

`✔` có · `◐` một phần · `✘` không · `—` không áp dụng.

### 1.1 Tử Vi — lớp lõi

| # | Concept | CALC | BASE | DOM | SYN | CAUS | PER | SRC | Status |
|---|---------|:----:|:----:|:---:|:---:|:----:|:---:|-----|--------|
| 1 | 14 chính tinh @ Mệnh | ✔ | ✔ 14/14 | ✘ **0/84** | ✘ | ✘ | ✘ | 4/14 VERIFIED, 4 SOURCE_PENDING, 6 PRODUCT_DECISION_REQUIRED | **PARTIAL** |
| 2 | 14 chính tinh @ 11 cung còn lại | ✔ | ✘ | ✘ | ✘ | ✘ | ✘ | — | **CALCULATED_ONLY** |
| 3 | Hai chính tinh đồng cung (synthesis) | ✔ | ✘ | ✘ | ✘ | ✘ | ✘ | — | **CALCULATED_ONLY** |
| 4 | Độ sáng Miếu/Vượng/Đắc/Bình/Hãm | ✔ 5 mức | ◐ **3 band** | ✔ 7/9 | ✘ | ✘ | ✘ | TEXTUAL_DOCTRINE (Vân Đằng), ấn bản chưa đối chiếu | **PARTIAL** |
| 5 | Cung (palace domain frame) | ✔ | ✔ 12/12 | ✘ 0/24 | ◐ | — | ✘ | policy | **PARTIAL** |
| 6 | Thân cư | ✔ | ✔ 6/6 | ✘ 0/24 | ◐ | — | ✘ | policy | **PARTIAL** |
| 7 | Mệnh–Cục sinh khắc | ✔ | ✔ 5/5 | ✘ 0/27 | ◐ | — | ✘ | policy | **PARTIAL** |
| 8 | Âm Dương thuận/nghịch | ✔ | ✔ 4/4 | ✘ 0/20 | ◐ | — | ✘ | policy | **PARTIAL** |
| 9 | Vòng Tràng Sinh (12 trạng thái) | ✔ | ✔ 12/12 | ◐ 33/38 (gần như chỉ HEALTH) | ✘ | ✘ | ✘ | policy | **PARTIAL** |
| 10 | Tràng Sinh — trajectory cả vòng | ✔ | ✘ | ✘ | ✘ | — | ✘ | — | **NOT_IMPLEMENTED** |
| 11 | Tứ Hóa nguyên cục (4) | ✔ | ✔ 4/4 | ✔ 20/21 | ✘ | ✘ | ✘ | Trung Châu, TEXTUAL_DOCTRINE | **PARTIAL** |
| 12 | Tứ Hóa gắn vào sao cụ thể | ✔ | ✘ | ✘ | ✘ | ✘ | ✘ | — | **CALCULATED_ONLY** |
| 13 | Tứ Hóa đại vận / lưu niên | ✔ | ✘ | ✘ | ✘ | ✘ | ◐ activation | — | **CALCULATED_ONLY** |
| 14 | Tuần / Triệt | ✔ | ✔ 2/2 | ✔ 8/8 | ✘ | ✘ | ✘ | SOURCE_PENDING | **PARTIAL** |
| 15 | Vô Chính Diệu | ✔ | ✔ 1/1 | ✔ 4/4 | ✘ | ✘ | ✘ | SOURCE_PENDING | **PARTIAL** |
| 16 | Sao mượn (borrowed stars) | ✔ | ✘ | ✘ | ✘ | ✘ | ✘ | `borrowed_policy=DIAGNOSTIC` | **STRUCTURAL_ONLY** |
| 17 | Tam hợp / xung chiếu / giáp / hội chiếu | ✔ đủ 9 facet | ✘ | ✘ | ◐ gián tiếp | ✘ | ✔ | — | **GEOMETRY_ONLY** |
| 18 | Quan hệ địa chi (8 loại) | ✔ 8/8 | ◐ **1/8** (chỉ LỤC HỢP) | ✘ | ◐ | ✘ | ✔ | SOURCE_PENDING | **PARTIAL** |
| 19 | STAR_FAMILY (Tử Phủ Vũ Tướng, Sát Phá Tham) | ✔ | ✘ | ✘ | ✘ | ✘ | — | SOURCE_PENDING | **STRUCTURAL_ONLY** |
| 20 | Cơ Nguyệt Đồng Lương | ✔ | ✘ | ✘ | ✘ | ✘ | — | SOURCE_PENDING | **STRUCTURAL_ONLY** |
| 21 | PATTERN_FAMILY ×4 (Cự Nhật, Nhật Nguyệt, Phủ Tướng, Tam Kỳ Gia Hội) | ✔ | ✘ | ✘ | ✘ | ✘ | — | (trống) | **METADATA_ONLY** |
| 22 | Named patterns / cách cục (26 concept) | ✔ | ✘ | ✘ | ✘ | ✘ | ◐ | **0/26 VERIFIED** | **SOURCE_PENDING** |
| 23 | Qualification (mạnh/vỡ/được đỡ) | ✔ nguyên liệu | ✘ **0 rule** | — | — | ✘ | — | — | **DISABLED_PENDING_DOCTRINE** |
| 24 | MajorChartArchitecture (bộ khung) | ✔ | ◐ 24 template cấu trúc | ✘ | ◐ | — | — | policy | **STRUCTURAL_ONLY** |
| 25 | Interaction (modifier × core, hóa × hóa, …) | ✔ | ✘ | ✘ | ✘ | **2 rule** | ✘ | SOURCE_PENDING | **PARTIAL** |

### 1.2 Đại vận / Lưu niên / Lưu nguyệt

| # | Concept | CALC | BASE | DOM | SYN | PER | Status |
|---|---------|:----:|:----:|:---:|:---:|:---:|--------|
| 26 | Đại vận — mapping, cung, tam phương tứ chính | ✔ 11 step | — | — | — | ✔ | **READY (structural)** |
| 27 | Đại vận — interpretation riêng của lớp | ✔ | ✘ | ✘ | ✘ | ◐ mang từ natal | **CALCULATED_ONLY** |
| 28 | Lưu niên — mapping, lưu Mệnh, activation | ✔ 12 step | — | — | — | ✔ | **READY (structural)** |
| 29 | Lưu niên — interpretation riêng của lớp | ✔ | ✘ | ✘ | ✘ | ◐ | **CALCULATED_ONLY** |
| 30 | Activation (natal palace được kích hoạt) | ✔ 3 type | ◐ | ✘ | ✘ | ✔ | **PARTIAL** |
| 31 | Cross-layer synthesis (natal × đại vận × lưu niên) | ✔ 7 relation type | ✘ | — | ✘ | ✘ | **DISABLED_PENDING_DOCTRINE** |
| 32 | **Lưu nguyệt** | ✘ | ✘ | ✘ | ✘ | ✘ | **NOT_IMPLEMENTED — CALCULATION_GAP** |

### 1.3 Bát Tự

| # | Concept | CALC | BASE | DOM | SYN | PER | Status |
|---|---------|:----:|:----:|:---:|:---:|:---:|--------|
| 33 | Nhật chủ (10 can) | ✔ | ✔ 10/10 | ✘ 0/195 | ✔ | ✔ | **PARTIAL** |
| 34 | Mạnh / yếu | ✔ | ✔ 4/4 | ✘ | ✔ | ✔ | **PARTIAL** |
| 35 | Thập Thần — exact (10) | ✔ | ✔ 10/10 | ✘ | ✔ | ✔ | **PARTIAL** |
| 36 | Thập Thần — group (5 nhóm × 4 mức) | ✔ | ✔ 20/20 | ✘ | ✔ | ✔ | **PARTIAL** |
| 37 | Interaction Thập Thần | ✔ | ✔ **5 rule** | ✘ | ✔ | ◐ | **PARTIAL** (registry interaction *duy nhất* thực sự có nội dung) |
| 38 | Cấu trúc / cách cục (格局) | ✘ | ✘ | — | — | — | **NOT_IMPLEMENTED** (`BAZI_STRUCTURE_NOT_CLASSICAL`) |
| 39 | **Dụng / Hỷ / Kỵ thần** | ✘ | ✘ | — | — | — | **NOT_IMPLEMENTED — CALCULATION_GAP** (`DUNG_THAN_NOT_READY`, gate công khai) |
| 40 | Đại vận Bát Tự | ✔ | ◐ 5 group content | ✘ | ◐ | ✔ | **PARTIAL** |
| 41 | Lưu niên Bát Tự | ✔ | ◐ | ✘ | ◐ | ✔ | **PARTIAL** |
| 42 | Tử Vi × Bát Tự cross-check | ✔ | ✔ 5 rule, 4 verdict | — | ✔ | ✔ | **READY** |

### 1.4 Phụ tinh

| # | Concept | Status |
|---|---------|--------|
| 43 | 16 phụ tinh (`canon.AUX_STAR_CODES`), catalog 110 sao trong `star_traits` | **IN_PROGRESS_EXTERNAL_TASK** — không audit, không duplicate |

---

## 2. Con số quan trọng nhất trong toàn bộ audit

**Domain projection chỉ phủ 72/249 câu (29%) của corpus Tử Vi, và gần như chỉ phủ trục HEALTH.**

| Scope | Số câu biểu đạt | Có projection | Phủ |
|-------|----------------:|--------------:|----:|
| **STAR_AT_MENH** | 84 | **0** | **0%** |
| TRANG_SINH_STAGE | 38 | 33 | 87% |
| MENH_CUC_RELATION | 27 | **0** | **0%** |
| THAN_CU | 24 | **0** | **0%** |
| PALACE_DOMAIN | 24 | **0** | **0%** |
| NATAL_TU_HOA | 21 | 20 | 95% |
| YIN_YANG_PROFILE | 20 | **0** | **0%** |
| BRIGHTNESS | 9 | 7 | 78% |
| TUAN_TRIET | 8 | 8 | 100% |
| VO_CHINH_DIEU | 4 | 4 | 100% |
| **Tổng Tử Vi** | **249** | **72** | **29%** |
| **Bát Tự** | **195** | **0** | **0%** |

Phân bố theo trục: `HEALTH=72, FAMILY=10, SELF=6, CAREER=5, WEALTH=3`. **62/72 câu chỉ tới đúng
một trục.**

### 2.1 Vì thế 49/3266 unanchored line là thiếu *knowledge* gì

`check_fate_reader_domain_projection.py` fail ở đúng mục 3 — *"most of 2.5 is written in health
vocabulary"* — với 49 dòng trên 14 lá số. Những dòng đó có hình dạng rất nhất quán:

```
1965/strength : Tự lập sớm nên ít phụ thuộc vào hoàn cảnh.
1978/strength : Dám nhận trách nhiệm và làm gương bằng việc thật.
1965/challenge: Khi bị chạm nguyên tắc thì phản ứng dễ mạnh hơn mức tình huống cần.
1978/strength : Vì trống nên ít ràng buộc: dựng lại nếp sinh hoạt từ đầu khá dễ.
```

Đây **không phải lỗi filter, không phải lỗi vocabulary, không phải lỗi prose**. Đây là:

> câu `positive_expression_vi` / `risk_expression_vi` của các rule **STAR_AT_MENH / THAN_CU /
> MENH_CUC / YIN_YANG** được phát nguyên văn (`KIND_VERBATIM`) vào trục HEALTH, vì **không có một
> entry nào của bốn scope đó trong `DOMAIN_INTERPRETATION_PROJECTION`**.

Bảng projection có 80 khóa, được xây dựng để chữa đúng trục 2.5, và chỉ từng được đổ nội dung cho
**các scope modifier** (Tràng Sinh, Tứ Hóa, Tuần/Triệt, VCD, độ sáng). Bốn scope mang nội dung
*tính cách* — tức là 155/249 câu, phần lõi nhất của bài luận — chưa bao giờ được viết bản
HEALTH/CAREER/WEALTH/FAMILY.

Đo được: `verbatim=251` so với `semantic=96` + `noun=153`. Số verbatim lớn hơn tổng hai loại có
dịch, và mỗi lần verbatim rơi vào một trục không phải SELF thì đó là một ứng viên unanchored.

**Kết luận:** 49 dòng ấy thiếu **DOMAIN_PROJECTABLE cho 4 scope lõi**, không thiếu gì khác. Đây là
MEANING_GAP thuần túy và là ví dụ sạch nhất trong toàn app của "calculation/structure đã đi trước
interpretation knowledge".

---

## 3. Chi tiết theo từng lớp được hỏi

### 3.1 — 14 chính tinh

* **Core meaning:** đủ 14/14, mỗi sao 1 `ProductRule` (`PR_STAR_AT_MENH_*_v1`), có `luan_giai_vi`,
  3 `positive_expression_vi`, 3 `dimensions`.
* **Nhưng cả 14 rule đều `topic_ids=('PERSONALITY',)` và `input_conditions{'palace': 'Mệnh'}`.**
  Không có chính tinh nào có meaning ở Quan Lộc, Tài Bạch, Phu Thê, Tật Ách hay bất kỳ cung nào
  khác. → **Toàn bộ 14 sao × 11 cung = 154 ô là CALCULATED_ONLY.**
* **Trạng thái Miếu/Vượng/Đắc/Bình/Hãm:** engine tính đủ 5 mức, nhưng meaning chỉ có **3 band**
  (`STRONG = Miếu|Vượng|Đắc`, `NEUTRAL = Bình`, `WEAK = Hãm`) và **không gắn với sao nào**. Nội dung
  là *"thiên hướng của sao biểu hiện tương đối thẳng và mạch lạc"* — một modifier chung, đúng như
  nghi ngờ trong đề bài. Không có "Thái Âm hãm" khác "Thất Sát hãm".
* **Hai chính tinh đồng cung:** không có scope nào cho tổ hợp. Hai rule cùng bắn và hai meaning
  đứng cạnh nhau; `synthesis` phát `NO_SYNTHESIS_RULE`. → **ghép, không phải synthesis.**
* **Provenance (`interpretation`, V1 source-locked):** chỉ **4/14** sao có doctrine khóa được ấn
  bản — Thiên Cơ, Thiên Đồng, Thiên Tướng, Thiên Lương. 4 sao `SOURCE_PENDING` (Vũ Khúc, Thái Âm,
  Tử Vi, Thái Dương — nguồn tả tính cách nhưng không nêu phạm vi Mệnh). **6 sao
  `PRODUCT_DECISION_REQUIRED`** (Thiên Phủ, Cự Môn, Thất Sát, Phá Quân, Tham Lang, Liêm Trinh) —
  nguồn nói rất rõ nhưng nội dung là phán định nhân cách / giàu nghèo / thọ yểu, bị §12/§16 chặn.
  Ba `PRODUCT_DECISIONS` đang treo chờ người quyết.

### 3.2 — Mệnh · Thân · Cục · Âm Dương

| Concept | CALCULATED | INTERPRETABLE |
|---|---|---|
| Âm Dương thuận/nghịch | ✔ | ✔ 4 rule (Dương Nam / Dương Nữ / Âm Nam / Âm Nữ) |
| Mệnh–Cục sinh khắc | ✔ | ✔ 5 rule (Cục sinh Mệnh, Mệnh sinh Cục, tương hòa, Mệnh khắc Cục, Cục khắc Mệnh) |
| Thân cư | ✔ | ✔ 6/6 cung hợp lệ |
| **Mệnh–Thân relationship** | ✔ | ✘ **không có rule cho quan hệ giữa hai cái** |
| Ngũ hành / nạp âm | ✔ (`foundation.ELEMENTS`, `MENH_CUC_LABELS_VI`) | ◐ chỉ qua Mệnh–Cục |
| Structural relationships khác | ✔ | ✘ |

Cả bốn nhóm có meaning đều **0% domain projection**. Đây là nền của mọi bài luận và nó chỉ nói được
ở trục SELF.

### 3.3 — Vòng Tràng Sinh

* **Meaning nền:** đủ **12/12** trạng thái, mỗi trạng thái 2 dimension
  (`LIFE_PHASE_TONE`/`CHANGE`/`EXPRESSION_MODE`/`RESOURCE`/`STABILITY`).
* **Domain projection:** 33/38 câu có entry — tỷ lệ cao nhất trong app sau Tứ Hóa. **Nhưng gần như
  toàn bộ là bản HEALTH.** Trên toàn bảng chỉ có 5 entry CAREER và 3 entry WEALTH.
* **Role modifier:** ✘ — Tràng Sinh không có vai trò riêng trong `synthesis_roles`; nó vào chung
  với các factor khác.
* **Trajectory cả vòng:** ✘ hoàn toàn. Engine đọc **từng trạng thái tại từng cung**, không có khái
  niệm "vòng đang đi lên / đang xuống", không có thứ tự đọc 12 cung như một quỹ đạo.
* **App có dùng quá meaning không?** Không. `TRANG_SINH_RULES` có `ring='TUVI_CUC'` tường minh và
  `topics=()`, nên nó chỉ vào bài qua projection và qua dimension — không tự phát ngôn chủ đề.

Trả lời chính xác câu hỏi ba tầng trong đề bài:

| Câu hỏi | Trạng thái |
|---|---|
| meaning của **Dưỡng** | ✔ `PR_TRANG_SINH_DUONG_v1` |
| meaning của **Dưỡng tại Quan Lộc** | ✘ — có cơ chế projection nhưng bản CAREER gần như không tồn tại (5 entry cho *toàn bộ* app) |
| **Dưỡng × một sao khác** | ✘ **NO_RULE** — không có interaction registry nào nhận cặp này |

### 3.4 — Tứ Hóa

* **Meaning nền:** ✔ 4/4, và là scope được projection tốt nhất (20/21 = 95%).
* **Meaning khi gắn vào sao:** ✘. `input_conditions` chỉ có `{'transformation': ..., 'layer':
  'NATAL'}`. "Hóa Kỵ" có nghĩa; "Cự Môn Hóa Kỵ" thì không — và rule cũ làm việc đó
  (`LEGACY_CU_MON_KY_CAREER`) đã bị gỡ và biến thành **forbidden claim**
  `automatic_legal_or_sales_career`.
* **Meaning theo domain:** ✔ qua projection (nhưng lại là HEALTH-heavy như trên).
* **Nguyên cục / đại vận / lưu niên:** chỉ **NATAL**. Tứ Hóa đại vận và lưu niên được *tính* và
  được ghi là `PERIOD_TRANSFORMATION_FACT` + activation, nhưng **không có rule meaning nào cho
  chúng**.
* **Interaction có doctrine:** đúng **1** — `RULE_HUA_KE_HUA_JI_SAME_PALACE_v1` (Khoa gặp Kỵ cùng
  cung), và nội dung của nó là một **chỉ thị đọc tách**, không phải một nghĩa tương tác.
* **Interaction bị guard chặn nhưng chưa có meaning:** `hoa_khoa_completely_cancels_hoa_ky`,
  `cross_layer_cancellation`, `guaranteed_no_loss`, `brightness_derived_verdict`,
  `tu_vi_scalar_score` — cùng 2 legacy rule đã gỡ (`LEGACY_HOA_X_BRIGHTNESS_MATRIX`,
  `LEGACY_ONLY_KY_MEETS_BRIGHTNESS`).

> **Trả lời thẳng câu hỏi:** app biết Tứ Hóa **nghĩa gì ở mức khí chung** (thêm nguồn lực / thêm
> quyền / thêm tri thức / thêm ma sát), và **chỉ biết nó là modifier** ở mọi mức cụ thể hơn — gắn
> sao, gắn cung, gắn lớp.

### 3.5 — Tuần / Triệt

* **Core meaning:** ✔ 2/2, phân biệt thật (Tuần = *quãng ngăn, cần thêm thời gian hoặc một bước
  trung gian*; Triệt = *chỗ gián đoạn, phải điều chỉnh/làm lại/đổi cách*).
* **Domain projection:** ✔ 8/8 = 100%.
* **Expression modifier:** ✔ — `VOID_EFFECTS` có 6 hiệu ứng hợp lệ (`delay`, `obstruction`,
  `attenuation`, `reversal`, `non_linear_manifestation`, `pattern_invalidation`).
* **Natal vs period:** chỉ NATAL (`layer='NATAL'` trong cả hai rule).
* **Interaction doctrine thực sự có:** ✘ — không rule nào. `RULE_PHU_QUAN_TUAN_SEPARATE_READ_v1`
  (Phá Quân + Tuần) là **SEPARATE_READ**, tức lại là một từ chối.
* **Các câu phổ biến:**

| Câu | Trạng thái hiện tại |
|---|---|
| "Triệt giải Kỵ" | **WITHHELD** — không có rule; `no_cancellation_language` là exception bắt buộc của mọi named rule |
| "Tuần làm yếu sao X" | **WITHHELD** — `LEGACY_VOID_MEANS_DELAY` đã bị gỡ vì áp một nghĩa cho mọi trường hợp |
| "Triệt = chậm" | **WITHHELD** — `triet_always_means_only_delay` là forbidden claim |
| "Cung có Tuần/Triệt thì luận theo phái Việt" | **REMOVED** — `LEGACY_VOID_OWNS_SCHOOL` |

Nguồn: `FR_TUAN_TRIET_MODIFIER_v2.0`, status **SOURCE_PENDING** — vị trí theo công thức cổ điển,
*ý nghĩa* chưa khóa nguồn.

### 3.6 — Vô Chính Diệu

* **VCD meaning:** ✔ 1 rule, projection 4/4.
* **Borrowed-star mechanism:** ✔ tính đủ — `borrowed_stars` là 1 trong 8 facet **bắt buộc** của
  `PalaceReadingContext`. Nhưng `borrowed_policy` của mọi pattern là **`DIAGNOSTIC`**: sao mượn
  không được dùng để cấu thành cách. Sao mượn **không có meaning riêng**.
* **Tam hợp / xung chiếu usage:** ✔ resolve, ✘ meaning (xem 3.7).
* **VCD + Tuần/Triệt:** ✘ NO_RULE. **VCD + modifier:** ✘ NO_RULE.
* Có **2 concept** liên quan trong registry: `MENH_VO_CHINH_DIEU` (NAMED_PATTERN, ACTIVE,
  SOURCE_PENDING) và `PALACE_VO_CHINH_DIEU` (PALACE_STATE, ACTIVE, SOURCE_PENDING). Cả hai
  `REPORT_IF_RELEVANT` — nói được là **có**, không nói được là **nghĩa gì thêm**.

### 3.7 — Geometry: tam hợp / xung chiếu / giáp / hội chiếu

Đây là chỗ khoảng cách giữa *tính* và *biết nghĩa* rộng nhất và dễ bị đọc nhầm nhất.

`PalaceReadingContext` resolve **9 facet**, 8 trong đó bắt buộc: `self_palace`, `tam_hop`,
`opposition`, `adjacency`, `flank_patterns`, `transformations`, `void_modifiers`,
`borrowed_stars` (+ `pattern_matches`). Về mặt dữ kiện, hình học đã **đầy đủ**.

Nhưng:

| Quan hệ | GEOMETRY_ONLY | HAS_RELATIONSHIP_MEANING | SYNTHESIS_READY |
|---|:---:|:---:|:---:|
| Tam hợp (cung) | ✔ | ✘ | ✘ |
| Xung chiếu (cung) | ✔ | ✘ | ✘ |
| Giáp — tổng quát | ✔ | ✘ | ✘ |
| Giáp — **Kình Dương/Đà La** | ✔ | ✔ `RULE_KINH_DA_FLANK_PALACE_v1` | ✔ |
| Hội chiếu / adjacency | ✔ | ✘ | ✘ |
| Địa chi — **LỤC HỢP** | ✔ | ✔ `RULE_BRANCH_LIU_HE_v1` | ✔ |
| Địa chi — lục xung, tam hợp, lục hại, tương hình, tương phá | ✔ | ✘ | ✘ |

**Trả lời câu hỏi trong đề bài:** "A tam hợp B" là fact. App **không** biết khi nào B thực sự
SUPPORTS / CONDITIONS / PRESSURES A từ hình học. Những từ đó *có* xuất hiện trong bài luận, nhưng
chúng đến từ chỗ khác:

> `deep_interpretation` sinh 6 loại quan hệ (`REINFORCES`, `LIMITS`, `CHANGES_EXPRESSION`,
> `CONDITIONS`, `TENSION`, `REDIRECTS`) **bằng cách so trùng `dimensions` giữa hai rule đã bắn** —
> `REINFORCES` nghĩa đen là *"hai rule khác nhau cùng khai một dimension"*. Đây là **kế toán
> dimension của chính app**, không phải doctrine tử vi.

Đó là một thiết kế hợp lệ và an toàn, nhưng nó có nghĩa là: **quan hệ trong bài luận không đến từ
hình học lá số.** Hai sao tam hợp nhau mà không trùng dimension thì không có quan hệ nào được nói;
hai factor không có quan hệ hình học nào mà trùng dimension thì lại được nói là "cùng chiều".

### 3.8 — MajorChartArchitecture / STAR_FAMILY

`architecture.SYSTEM_IDS = (TU_PHU_VU_TUONG, SAT_PHA_THAM, CO_NGUYET_DONG_LUONG)`.

| Family | Phân loại | Ghi chú đo được |
|---|---|---|
| Tử Phủ Vũ Tướng | **STRUCTURAL_ONLY** | `TU_PHU_VU_TUONG_FAMILY`, STAR_FAMILY, **DIAGNOSTIC_ONLY** — lý do ghi trong registry: quan hệ hội hợp của 4 chính tinh là quan hệ giữa các *sao*, không phải cấu trúc có vị trí |
| Sát Phá Tham | **STRUCTURAL_ONLY** | `SAT_PHA_THAM_FAMILY`, **DIAGNOSTIC_ONLY** — lý do: ba sao **vĩnh viễn** hội tam hợp theo cấu tạo hệ sao ⇒ có mặt trên **mọi** lá số; "một mệnh đề đúng với mọi người không phải một phát hiện" |
| Cơ Nguyệt Đồng Lương | ◐ | `CO_NGUYET_DONG_LUONG_MENH_DAN_THAN` là NAMED_PATTERN, ACTIVE, REPORT_IF_RELEVANT — nhưng `source_status=SOURCE_PENDING` ⇒ không có doctrine meaning |
| Cự Nhật / Nhật Nguyệt / Phủ Tướng / Tam Kỳ Gia Hội | **METADATA_ONLY** | 4 `PATTERN_FAMILY`, DIAGNOSTIC_ONLY, source_status trống |

* **Family nào có doctrine meaning:** **không có family nào.**
* **Family nào có thể synthesis từ approved component meanings:** về lý thuyết cả ba hệ chính, vì
  14 chính tinh đều đã có meaning nền — nhưng chỉ ở Mệnh, nên synthesis chỉ khả thi khi trục đi qua
  Mệnh.
* **Family nào hoàn toàn thiếu interpretation:** cả 6 (3 hệ + 4 PATTERN_FAMILY, trừ phần chồng lấn).

`architecture_synthesis` có **24 template** và chúng thuần cấu trúc — "xương sống là trục X", "phía
đối diện là Y", "Thân cư trên/ngoài trục". Có một template nói thẳng ra giới hạn:

> *"Trên trục này chưa có hướng nào được hai căn cứ khác nhau cùng nêu, nên phần luận chung của bộ
> khung được để mở thay vì suy thêm."*

Tức là bộ khung **cố ý không suy meaning từ tên family** — đúng như đề bài mô tả, và đã được đo xác
nhận.

### 3.9 — Named patterns / cách cục

`pattern_registry_v2` = **26 concept** (`FR_PATTERN_REGISTRY@2.0`), `patterns.DEFINITIONS` = 17 ở
V1.

Theo ontology: `DESCRIPTIVE_CONFIGURATION` 8 · `FLANK_PATTERN` 6 · `NAMED_PATTERN` 4 ·
`PATTERN_FAMILY` 4 · `STAR_FAMILY` 2 · `PALACE_STATE` 1 · `TRANSFORMATION_PATTERN` 1.

Theo status: `ACTIVE` 18 · `METADATA_ONLY` 4 · `SOURCE_PENDING` 2 · `ARCHITECTURE_PENDING` 1 ·
`PREREQUISITE_PENDING` 1.

Theo reportability: `REPORT_IF_RELEVANT` 16 · `DIAGNOSTIC_ONLY` 10 · **`ALWAYS_REPORT` 0**.

**Theo provenance: `SOURCE_PENDING` 14 · `SOURCE_NOT_FOUND` 8 · trống 4 · `VERIFIED` 0.**

> **0/26 concept có nguồn đã xác minh.** Engine detect được 26 khái niệm và **không được phép luận
> một cái nào** — chúng chỉ được *nêu tên* ở dạng mô tả ("Không và Kiếp đồng cung tại cung X") chứ
> không được gọi là "có cách" và không có nghĩa kèm theo.

Các ứng viên mà đề bài nhắc, đối chiếu với code thật:

| Ứng viên | Có trong code? | Trạng thái |
|---|---|---|
| Cự Cơ | ◐ | `CU_NHAT_FAMILY` (METADATA_ONLY) + `CU_NHAT_DONG_CUNG_DAN_THAN` — một tên phủ ít nhất hai cấu trúc, §10 giữ ở mức họ |
| Hỏa Tham | ✘ | Không có concept. Có `HOA_LINH_DONG_CUNG_CONFIG` (Hỏa–Linh), SOURCE_NOT_FOUND |
| Lộc–Quyền giáp Mệnh | ✘ | Không có. `GIAP_KINH_DA_HOA_KY_MENH` là TRANSFORMATION_PATTERN duy nhất, **ARCHITECTURE_PENDING** |
| Quân Thần Khánh Hội | ✘ | Không có concept nào |
| Mã Đầu Đới Kiếm | ✔ | `MA_DAU_DOI_KIEM_VIETNAMESE`, status **SOURCE_PENDING**, DIAGNOSTIC_ONLY |
| Sát Phá Tham hội Mệnh | ✔ | `SAT_PHA_THAM_HOI_MENH`, **SOURCE_PENDING**, DIAGNOSTIC_ONLY |
| Quý tinh giáp Mệnh | ✔ | `QUY_TINH_GIAP_MENH`, **PREREQUISITE_PENDING** |

**Retire / disabled:** 1 rule retirement chính thức
(`CO_CU_MAO_NATAL_KHOA_KY_TRIET_DIEN` → `DISABLED_PENDING_DOCTRINE`, 2026-08-18, có regression
fixture "6/5/1987 10:00 nữ") và 8 `REMOVED_RULES` legacy.

**Qualification:** `qualification.RULES == []`. Ổ cắm đã dựng đủ — 7 `INGREDIENT_TYPES`, 6
`EFFECT_TYPES`, 4 `UNRESOLVED_REASONS`, 7 `FORBIDDEN_QUALIFICATION_STATUSES`, 15 `SCORING_KEYS` bị
cấm — và **không có một quy tắc nào cắm vào**. Nghĩa là: app biết chính xác cách *từ chối* nói một
cách cục là mạnh hay vỡ, và không biết cách nói.

### 3.10 — Interaction knowledge (mục quan trọng nhất)

**Guard rất đầy đủ:**

* `causal_guard`: **9 causal family** (RESOLVES, RESCUES, CONTROLS, BREAKS, STRENGTHENS, WEAKENS,
  NULLIFIES, CHANGES_NATURE, NEUTRALISES), **62 dạng động từ chuẩn hóa**, **110 tên factor**, 12
  cụm không-nhân-quả để tránh false positive.
* `synthesis`: 8 `FORBIDDEN_CLAIMS`, 6 `EXCEPTIONS` bắt buộc, 8 `REMOVED_RULES`, 26 `RESULT_TAGS`,
  7 `RELATION_TYPES` cross-layer.
* `product_safety`: 12 category, 11 chuỗi chỉ mức chắc chắn, 8 chuỗi bị chặn.

**Doctrine thì gần như trống:**

| Loại interaction | Có doctrine | Ghi chú |
|---|:---:|---|
| Compositional (REINFORCES/LIMITS/CONDITIONS/TENSION/CHANGES_EXPRESSION/REDIRECTS) | ✔ 6 loại | **Sinh từ trùng `dimensions`, không phải doctrine tử vi** |
| Causal có doctrine tường minh | **2** | `RULE_KINH_DA_FLANK_PALACE_v1`, `RULE_BRANCH_LIU_HE_v1` |
| Causal bị cấm tuyệt đối | 8 forbidden claim + 9 family verb | |
| **modifier × core** | ✘ | NO_RULE — độ sáng × sao, Tuần/Triệt × sao, Tứ Hóa × sao |
| **modifier × modifier** | ✘ | NO_RULE — Tuần × Triệt, Triệt × Hóa Kỵ |
| **transformation × star** | ✘ | NO_RULE (legacy đã gỡ) |
| **transformation × transformation** | ◐ 1 | Khoa+Kỵ ⇒ **SEPARATE_READ**, tức từ chối |
| **pattern × modifier** | ✘ | Chính là `qualification`, và nó rỗng |
| **cross-layer** (natal × đại vận × lưu niên) | ✘ | 7 relation type được tính, `cross_layer_cancellation` bị cấm, không rule nào kết luận |

Toàn hệ Tử Vi: **6 named rule**, trong đó
1 `DISABLED_PENDING_DOCTRINE` +
2 là chỉ thị đọc tách (`SEPARATE_READ_DIRECTIVE`) +
1 là quy ước gọi tên cung theo lớp (`PALACE_LAYER_RESOLUTION`, không phải tử vi) ⇒
**còn đúng 2 rule phát ngôn một tương tác thật.** Và cả 6 đều có
`source_location = 'SOURCE_PENDING'`.

Đối chiếu để thấy tỉ lệ: `bazi_interactions` — hệ *phụ* của app — có **5 rule tương tác đầy đủ nội
dung** (`meaning_vi` theo 3 thế BALANCED / LEFT_LEADS / RIGHT_LEADS, positive + risk + limitations).
**Bát Tự biết nhiều về tương tác hơn Tử Vi.**

### 3.11 — Palace / domain meaning (12 cung)

* **Domain meaning bản thân:** ✔ 12/12 `PR_PALACE_*_v1`, mỗi cung có `luan_giai_vi` thật và
  `topic_ids` ánh xạ đúng (Quan Lộc→CAREER, Tật Ách→HEALTH, Huynh Đệ→FAMILY+SOCIAL…).
* **Palace frame có phải chỉ là section definition không?** Không — có **semantic contract** thật:
  `DOMAIN_CONTRACTS` cho 5 trục, mỗi trục có `question`, `subject`, `oblique` và một tập
  `relevant_dimensions`. `product_synthesis.PALACE_FRAME` phủ 12/12,
  `palace_mechanism.PALACE_TEMPLATES` 22 template.
* **Nhưng `PALACE_RULES` chỉ nhận `input_fact_types=('palace_mapping',)`** — tức meaning của cung
  **không biết trong cung có sao gì**. Cung là một cái khung; nội dung đổ vào khung đến từ các rule
  khác, và các rule đó (chính tinh) lại chỉ có nghĩa ở Mệnh.
* **Domain projection coverage:** 0/24 cho chính scope PALACE_DOMAIN.
* **Cung nào phải dùng generic prose nhiều nhất:** Tật Ách (trục HEALTH) — đo được bằng chính 49
  dòng unanchored, và bằng việc 72/80 entry projection tồn tại là để chữa riêng trục này.

### 3.12 — Đại vận / Lưu niên / Lưu nguyệt

**CALCULATION vs MEANING, tách bạch:**

| | CALCULATION_GAP | MEANING_GAP |
|---|---|---|
| Đại vận | ✘ (đủ 11 step, có `DecadeReadingContext`) | ✔ **không có rule meaning nào cho lớp đại vận** |
| Lưu niên | ✘ (đủ 12 step, có `AnnualReadingContext`) | ✔ **không có rule meaning nào cho lớp lưu niên** |
| Lưu nguyệt | ✔ **không có lớp tháng nào cả** | ✔ |

* **Engine tính được period facts nào:** mapping cung theo lớp, lưu Mệnh, tam phương tứ chính của
  lớp, Tứ Hóa của lớp, sao lưu, natal palace được kích hoạt, chồng lấn đại vận–lưu niên, tham chiếu
  pattern cùng lớp, đối chiếu Bát Tự.
* **Meaning mang từ natal sang period:** ✔ qua `9_THEMES_FROM_LICENSED_CLAIMS` /
  `10_OPPORTUNITIES_ONLY_IF_LICENSED` — **chỉ mang lại claim đã duyệt**, không sinh nghĩa mới.
* **Period-specific meaning:** ✘ hoàn toàn. `NATAL_TU_HOA` là scope Tứ Hóa duy nhất.
* **Cái gì chỉ là activation:** 3 `ACTIVATION_TYPES` — `STRUCTURAL_OVERLAY`,
  `STRUCTURAL_TAM_PHUONG_TU_CHINH`, `PERIOD_TRANSFORMATION_ON_NATAL_PALACE`. Đây là **toàn bộ** nội
  dung "period" hiện có.
* **Cái gì có synthesis:** chỉ Bát Tự cross-check (bắt buộc mỗi đại vận) và `provenance` 4 tầng
  (có `RANK` và **từ chối nâng cấp** provenance).
* `annual.BLOCKED_ASSERTIONS` (5) + `decade.BLOCKED_ASSERTIONS` (5) + `natal_synthesis` (3) = 13
  mệnh đề bị chặn ở lớp period. Guard lại đầy hơn doctrine.
* **Lưu nguyệt:** `LUU_NGUYET_NOT_READY`, ô trống trung thực, ghi rõ *"searched for, not found"*.
  Đây là **CALCULATION_GAP** — cần cách tính trước, chưa phải chuyện meaning.

### 3.13 — Bát Tự

* **Nhật chủ:** ✔ 10/10 (`BPR_DAY_MASTER_*_v1`), nội dung sâu (`luan_giai_vi` + 3 positive + 2
  risk + `conditions_vi` tự giới hạn).
* **Mạnh / yếu:** ✔ 4 mức, ruleset khóa `BAZI_STRENGTH_CANONICAL_v1.0`.
* **Thập Thần:** ✔ 10 exact + 20 group (5 nhóm × 4 mức) = 30 rule.
* **Interaction Thập Thần:** ✔ **5 rule** — `OUTPUT_TO_WEALTH`, `OFFICER_WITH_RESOURCE`,
  `WEALTH_WITH_OFFICER`, `PEERS_WITH_WEALTH`, `RESOURCE_WITH_PEERS`. Mỗi rule có `meaning_vi` theo
  3 thế cân bằng. **Đây là registry interaction duy nhất trong toàn app có nội dung thật.**
* **Cấu trúc / cách cục (格局):** ✘ — `structure_note = 'BAZI_STRUCTURE_NOT_CLASSICAL'`, không rule
  nào gán 格局.
* **Dụng / Hỷ / Kỵ thần:** ✘ **CALCULATION_GAP**. `dung_than_audit()` trả về **luôn luôn**
  `DUNG_THAN_NOT_READY` kèm bằng chứng, và bản đọc nói thẳng với người dùng rằng nó không kết luận
  phần này. Không có hàm/hằng/bảng nào trong `fate_reader` tính dụng thần.
* **Đại vận / lưu niên Bát Tự:** ◐ — `bazi_periods.PERIOD_GROUP_CONTENT` 5 nhóm, tức có nội dung ở
  **mức nhóm thập thần**, không ở mức can chi cụ thể.
* **Domain projection:** **0/195 câu.** Bát Tự chưa từng được projection chạm tới.
* **Tử Vi × Bát Tự cross-check:** ✔ `product_crosscheck` — 5 rule nhóm, 4 verdict, 3 chiều đối
  chiếu. Hoạt động tốt và là một trong số ít chỗ **READY**.

---

## 4. Trả lời A–F

### A. Gap nghiêm trọng nhất với chất lượng bài luận hiện tại

1. **14 chính tinh không có domain projection (0/84) và không có nghĩa ngoài Mệnh.** Đây vừa là
   nguyên nhân trực tiếp của 49 dòng unanchored, vừa là lý do mọi mục chuyên đề (Quan Lộc, Tài
   Bạch, Phu Thê…) phải nói về sao bằng ngôn ngữ tính cách mượn từ Mệnh.
2. **Interaction knowledge trống (2 rule thật).** Bài luận có thể liệt kê đúng mọi yếu tố và vẫn
   không nói được yếu tố nào đang điều kiện hóa yếu tố nào — phần mà người đọc coi là "luận".
3. **Quan hệ hình học không có nghĩa.** Tam hợp/xung chiếu được resolve đủ nhưng quan hệ trong bài
   lại sinh từ trùng dimension, nên bài luận có thể nối hai thứ không liên quan về hình học và bỏ
   sót hai thứ có liên quan.
4. **Độ sáng chỉ 3 band và mù sao.** Mất một trong những nguồn phân hóa mạnh nhất giữa hai lá số.
5. **Không có period-specific meaning.** Đại vận và lưu niên đọc lại claim nguyên cục; phần người
   dùng quan tâm nhất ("năm nay thì sao") là phần nghèo nghĩa nhất.

### B. Engine tính rất tốt nhưng gần như chưa biết nghĩa

| | Bằng chứng |
|---|---|
| Hình học cung (tam hợp, xung chiếu, giáp, adjacency, hội chiếu) | 8 facet bắt buộc resolve đủ; 1/7 quan hệ có meaning |
| Quan hệ địa chi | 8 loại tính đủ, **1** có rule (lục hợp) |
| Named patterns / cách cục | 26 concept detect được, **0** có nguồn xác minh |
| STAR_FAMILY & PATTERN_FAMILY | 6 họ nhận diện đủ, **0** có doctrine |
| Sao mượn (VCD) | tính đủ, policy `DIAGNOSTIC`, không nghĩa |
| Tứ Hóa đại vận / lưu niên | tính đủ + activation, **0** rule meaning |
| Cross-layer relations | 7 relation type tính đủ, **0** kết luận |
| Chính tinh ở 11 cung ngoài Mệnh | an sao đúng, **0** meaning |
| Qualification ingredients | 7 loại nguyên liệu thu thập đủ, **0** rule |

### C. Có meaning nhưng thiếu domain projection

Đây là nhóm **rẻ nhất để đóng** vì nghĩa đã có sẵn, chỉ thiếu bản dịch sang trục.

| Scope | Câu chưa projectable |
|---|---:|
| STAR_AT_MENH | **84** |
| MENH_CUC_RELATION | 27 |
| THAN_CU | 24 |
| PALACE_DOMAIN | 24 |
| YIN_YANG_PROFILE | 20 |
| TRANG_SINH_STAGE (phần còn lại) | 5 |
| BRIGHTNESS (phần còn lại) | 2 |
| NATAL_TU_HOA (phần còn lại) | 1 |
| **Bát Tự (toàn bộ)** | **195** |
| **Tổng** | **382** |

Và ngay cả 72 câu *đã* projectable cũng lệch nặng: 72 bản HEALTH so với 5 CAREER, 3 WEALTH, 6
SELF, 10 FAMILY. Bốn trục ngoài HEALTH gần như chưa có gì.

### D. Có meaning riêng lẻ nhưng thiếu synthesis / interaction

* Hai chính tinh đồng cung → hai meaning đứng cạnh nhau, `NO_SYNTHESIS_RULE`.
* Chính tinh × độ sáng → `LEGACY_HOA_X_BRIGHTNESS_MATRIX` đã gỡ, chưa có gì thay.
* Chính tinh × Tứ Hóa → không rule.
* Tứ Hóa × Tứ Hóa → 1 rule, và nó nói "đọc tách".
* Tuần/Triệt × bất kỳ thứ gì → không rule.
* Tràng Sinh × sao → không rule.
* VCD × modifier → không rule.
* Pattern × modifier → chính là qualification, rỗng.
* Mệnh × Thân → có meaning từng cái, không có meaning quan hệ.
* Natal × period → 7 relation type, 0 kết luận.

### E. Guard chặt hơn doctrine — app biết rất rõ "không được nói gì"

Đây là câu hỏi cho ra tỉ lệ rõ nhất trong toàn bộ audit:

| Bên guard | Bên doctrine |
|---|---|
| 9 causal family | **2** rule tương tác thật |
| 62 dạng động từ nhân quả chuẩn hóa | |
| 110 tên factor nhận diện được | |
| 8 FORBIDDEN_CLAIMS | |
| 8 REMOVED_RULES + 1 retirement chính thức | |
| 6 EXCEPTIONS bắt buộc mỗi rule | |
| 7 FORBIDDEN_QUALIFICATION_STATUSES + 10 FORBIDDEN_EFFECT_TYPES + 15 SCORING_KEYS bị cấm | **0** qualification rule |
| 19 FORBIDDEN_SUBJECTS + 11 FORBIDDEN_ABSOLUTES (`product_interpretation`) | |
| 13 BLOCKED_ASSERTIONS ở lớp period | **0** period meaning rule |
| 12 category + 8 chuỗi chặn (`product_safety`) | |
| 19 VIOLATION_CODES (`claims`) | |

Cụ thể những chỗ guard tồn tại mà doctrine chưa có:

1. `qualification` — ổ cắm hoàn chỉnh, registry rỗng. **Đây là ví dụ thuần khiết nhất.**
2. `causal_guard` — biết chặn 9 họ nhân quả trên 110 factor; có 2 doctrine để cho phép.
3. `cross_layer_cancellation` — cấm, và cũng không có rule nào nói cross-layer *được* nói gì.
4. `hoa_khoa_completely_cancels_hoa_ky` — cấm; rule thay thế chỉ nói "đọc tách".
5. `triet_always_means_only_delay` — cấm; `VOID_EFFECTS` có 6 hiệu ứng hợp lệ nhưng **không rule
   nào chọn hiệu ứng nào cho trường hợp nào**.
6. `brightness_derived_verdict` — cấm suy dấu cát–hung từ độ sáng; và không có gì cho phép suy bất
   cứ điều gì cụ thể hơn từ độ sáng.
7. `automatic_legal_or_sales_career` — cấm; không có rule nghề nghiệp nào thay thế.
8. `reportability` — 10 concept DIAGNOSTIC_ONLY, **0** ALWAYS_REPORT.
9. `FORBIDDEN_SUBJECTS` (19) — biết 19 chủ đề không được chạm; số chủ đề có rule là 10.

**Nhận định:** hệ thống refusal đã trưởng thành hơn hệ thống knowledge khoảng một bậc độ lớn. Điều
này không sai — nó là lý do app an toàn — nhưng nó có nghĩa là **thêm doctrine bây giờ rẻ và ít
rủi ro hơn bình thường rất nhiều**, vì mọi lối thoát sai đã bị bịt sẵn.

### F. Thứ tự đóng gap — roadmap đề xuất

#### P0 — trực tiếp làm bài luận hiện tại thiếu/sai trọng tâm

| # | Việc | Vì sao P0 |
|---|---|---|
| P0.1 | **Domain projection cho STAR_AT_MENH (84 câu × 5 trục)** | Đóng luôn 49 dòng unanchored; nghĩa đã có, chỉ thiếu bản dịch; không cần nguồn mới |
| P0.2 | **Projection cho MENH_CUC / THAN_CU / PALACE_DOMAIN / YIN_YANG (95 câu)** | Cùng lý do, cùng cơ chế, là phần nền của mọi mục |
| P0.3 | **Cân lại projection ngoài HEALTH** — CAREER 5, WEALTH 3, SELF 6, FAMILY 10 | Bảng hiện nghiêng gần như hoàn toàn về một trục; 4 mục chuyên đề còn lại đang ăn generic |
| P0.4 | **Quyết 3 `PRODUCT_DECISIONS` đang treo** (edition adoption, school import, harsh doctrine) | Đang khóa 10/14 chính tinh khỏi doctrine có nguồn; là quyết định của người, không phải việc kỹ thuật |

#### P1 — cần để bài luận đủ sâu

| # | Việc |
|---|---|
| P1.1 | **Chính tinh × cung** — mở `STAR_AT_MENH` thành `STAR_AT_PALACE`, ưu tiên Quan Lộc / Tài Bạch / Phu Thê / Tật Ách |
| P1.2 | **Interaction doctrine tối thiểu**: modifier × core (Tuần/Triệt × sao, Tứ Hóa × sao, độ sáng × sao) — cắm vào `synthesis.RULES`, đúng hình dạng `NamedRule` đã có |
| P1.3 | **Meaning cho quan hệ hình học**: tam hợp, xung chiếu, giáp tổng quát — để "B supports A" đến từ lá số chứ không từ trùng dimension |
| P1.4 | **6 quan hệ địa chi còn lại** (lục xung, tam hợp, lục hại, tương hình, tương phá) — đã có đúng khuôn `RULE_BRANCH_LIU_HE_v1` để nhân bản |
| P1.5 | **Độ sáng: 3 band → 5 trạng thái**, và cho phép gắn sao |
| P1.6 | **Domain projection cho Bát Tự (195 câu)** |
| P1.7 | **Period-specific meaning**: Tứ Hóa đại vận / lưu niên — mở rộng scope ngoài `NATAL` |

#### P2 — nâng cao / named doctrine

| # | Việc |
|---|---|
| P2.1 | **Đổ `qualification.RULES`** — ổ cắm đã sẵn, 7 nguyên liệu × 6 hiệu ứng |
| P2.2 | **Khóa nguồn cho named patterns** — 26 concept, 0 VERIFIED; bắt đầu từ 4 NAMED_PATTERN đang ACTIVE |
| P2.3 | **Doctrine cho STAR_FAMILY** — hoặc quyết định dứt khoát rằng chúng vĩnh viễn STRUCTURAL_ONLY (Sát Phá Tham có mặt trên mọi lá số nên có lẽ đúng là nên vậy) |
| P2.4 | **Hai chính tinh đồng cung** — synthesis thật cho ~số cặp thực tế xảy ra |
| P2.5 | **Cross-layer doctrine** — 7 relation type đang tính mà không kết luận |
| P2.6 | Nâng 22 nguồn `SOURCE_PENDING` / 13 `NEEDS_REVIEW` (hiện chỉ 4/42 VERIFIED) |

#### P3 — future

| # | Việc |
|---|---|
| P3.1 | **Lưu nguyệt** — cần *calculation* trước, không phải meaning |
| P3.2 | **Dụng / Hỷ / Kỵ thần** — cần phương pháp tất định trước |
| P3.3 | **格局 Bát Tự** |
| P3.4 | **Tràng Sinh trajectory** — đọc cả vòng như một quỹ đạo thay vì 12 điểm rời |
| P3.5 | **Mệnh–Thân relationship** như một concept riêng |
| P3.6 | Nghĩa cho sao mượn (VCD) ngoài mức `DIAGNOSTIC` |

---

## 5. Ghi chú về phương pháp

* Số liệu lấy bằng cách import 80 module `fate_reader` (Python 3.11) và đếm registry trực tiếp;
  0 lỗi import.
* Số 49/3266 và phân bố `noun/semantic/verbatim/withheld` lấy từ lần chạy thật
  `python webapp\tools\check_fate_reader_domain_projection.py` (exit 1, đúng như known failure).
* Số phủ projection tính bằng cách so **chính xác từng chuỗi** `positive_expression_vi` +
  `risk_expression_vi` của mọi rule với khóa của `DOMAIN_INTERPRETATION_PROJECTION` — đúng cơ chế
  tra cứu mà runtime dùng.
* Không có file nào của app bị sửa trong audit này.
