# Fate Reader — Auxiliary Star Semantic Fidelity & Provenance Audit

**Ngày:** 2026-08-22 · **Registry được audit:** `FR_AUX_STAR_REGISTRY_v1.0` ·
**Audit id:** `FR_AUX_STAR_PROVENANCE_AUDIT_v1`

**Loại:** AUDIT ONLY — **không sửa một chữ nào trong registry**, không thêm sao, không thêm nghĩa,
không thêm source record, không đổi role, không mở Đại vận / Lưu niên. Đúng yêu cầu: *giữ nguyên
auxiliary-star registry vừa ship, không mở rộng thêm.*

> **Đã được trả lời — đọc kèm.** `FR_AUX_STAR_REGISTRY_v1.1` đã sửa theo audit này:
> [`aux_star_semantic_fidelity_v11.md`](./aux_star_semantic_fidelity_v11.md) là BEFORE/AFTER của
> từng thay đổi. **Tài liệu dưới đây mô tả registry v1.0** và được giữ nguyên như bản ghi của phát
> hiện; mọi con số trong đó là con số **trước** khi sửa. Riêng phần §10 (khuyến nghị) nay đã có
> trạng thái: #1 #2 #3 #4 #5 #7 #8 đã làm, #6 chưa (là quyết định doctrine), và P3 giữ nguyên vì sửa
> nó là thêm doctrine mới. Tool `fate_reader_aux_star_provenance_audit.py` đã được cập nhật sang
> v1.1 và nay **khẳng định** các phát hiện thay vì chỉ in ra.

Mọi con số trong tài liệu này được **đo trực tiếp từ code**, bằng
`webapp/tools/fate_reader_aux_star_provenance_audit.py`. Chạy lại bất cứ lúc nào:

```powershell
cd webapp
python tools\fate_reader_aux_star_provenance_audit.py
```

Tool đó **không phải là bản sao của tài liệu này** — nó là bản gốc. Nó giữ 69 phán quyết dưới dạng
dữ liệu, hỏi registry xem có đúng 69 sao đang phát ngôn hay không (hỏi registry, không hỏi chính
nó), và **vân tay từng câu nó đã phán quyết**. Sửa một nghĩa trong `aux_stars.py` mà không đọc lại
sao đó thì tool báo `MEANING CHANGED` và exit 1. Một audit không có ràng buộc đó thì sau một lần
sửa nó không còn phân biệt được với một audit đã sai.

---

## 0. Một câu trả lời trước khi vào bảng

Registry **không nói quá doctrine ở chỗ dễ nghĩ là nó sẽ nói quá.** 14 sao được nêu đích danh trong
đề bài — Không, Kiếp, Kình, Đà, Hỏa, Linh, Phục Binh, Thiên Không, Đào Hoa, Thiên Mã, Lộc Tồn,
Khôi/Việt, Xương/Khúc, Tả/Hữu — hầu hết đều được **hạ mức** so với nguồn, không phải nâng mức:
Bạch Hổ mất "tai nạn huyết quang", Bệnh Phù mất "bệnh tật", Thiên Diêu mất "dâm dật", Thiên Mã mất
"xuất ngoại", Đào Hoa mất "chuyện tình cảm". Boundary được **render**, không chỉ lưu. Đó là phần
làm tốt và nên giữ nguyên.

Chỗ meaning bị thêm vào **không nằm ở nghĩa nền. Nó nằm ở lớp chiếu.** Ba con số đo được nói hết:

1. **69/69 sao có placeholder ở `core`. 0/69 có placeholder ở `favourable` và `difficult`.** Nên
   `substitute_noun` là **no-op** trên hai vế biểu hiện, và đo thực tế: **69/69 sao có
   `favourable` và `difficult` giống hệt nhau ở cả năm trục.** Hai phần ba nội dung mỗi lượt đọc
   phụ tinh **chưa từng được chiếu**, chỉ được đặt dưới một cái tiêu đề miền.
2. **34 override theo trục chỉ thay `core`.** Kể cả 12 sao đã được viết tay riêng cho trục sức
   khoẻ, hai vế biểu hiện vẫn là bản chung.
3. **45 core được chiếu vào trục sức khoẻ bằng cách thay danh từ, và `dp.leaks()` bắt được 0.**
   Guard là **từ điển từ vựng (30 cụm), không phải guard ngữ nghĩa** — một mệnh đề thuộc trọn về
   miền khác vẫn lọt nếu nó tránh 30 cụm đó.

Kết quả của ba điều trên là những câu như thế này đang được in ra dưới nhãn "nền sức khoẻ":

> **Quan Phù @ Tật Ách** — *"Nền sức khỏe hay vướng giấy tờ, quy định và lời ra tiếng vào."*

Đây **không phải lỗi của registry**, cũng không phải lỗi doctrine. Nghĩa nền của Quan Phù ("quan
phi, vướng cửa quan") bám sát nguồn. Lỗi nằm ở giả định rằng **một nghĩa nền đúng, sau khi thay
danh từ, vẫn còn đúng ở mọi miền**. Với 45 sao ở trục sức khoẻ, giả định đó sai.

---

## 1. Phạm vi

| | |
| - | - |
| Engine đặt | **90** phụ tinh (`tuvi.star_inventory`) |
| Registry phủ | 90/90, mỗi sao đúng một status |
| Có nghĩa do **registry này** viết | **69** = 81 `INTERPRETABLE` − 12 vòng Tràng Sinh (`product_interpretation` sở hữu) |
| Không phát ngôn | 9 (4 `CONTEXT_ONLY`, 4 `SOURCE_PENDING`, 1 `PRODUCT_DECISION_REQUIRED`) |

**69 sao trong audit này là 69 sao đang thực sự nói với người đọc.** 12 sao vòng Tràng Sinh nằm
ngoài phạm vi vì registry cố ý im lặng ở đó, và 9 sao bị giữ lại thì đã có lý do viết sẵn — cả hai
quyết định đó đều đúng và audit này không đụng tới.

---

## 2. Thang phân loại

Bốn nhãn trả lời **khoảng cách giữa câu đang in và điều nguồn thực sự nói**, xếp theo khoảng cách.
Chúng **không phải thang chất lượng**: một `PRODUCT_ABSTRACTION_FROM_SOURCE` tốt có giá trị hơn một
`SOURCE_SUPPORTED_SEMANTIC` rụt rè. Chúng chỉ nói **cái gì bảo vệ được bằng cách chỉ vào sách, và
cái gì thì không.**

| Nhãn | Nghĩa |
| ---- | ----- |
| `SOURCE_SUPPORTED_SEMANTIC` | Mệnh đề nền là **phát biểu lại** một trường nghĩa mà nguồn Việt ngữ cổ điển nói bằng những chữ tương đương. Đổi giọng, không đổi tuyên bố. |
| `PRODUCT_ABSTRACTION_FROM_SOURCE` | Nguồn nói ở mức **sự việc / kết quả**; sản phẩm nâng lên mức **cơ chế / chiều**. Truy được về nguồn, nhưng **bước nâng là của sản phẩm** — và đó chính là chỗ nghĩa âm thầm nở ra. |
| `PRODUCT_INTERPRETATION_ONLY` | Câu hợp lý do sản phẩm nghĩ ra. Nguồn hoặc im lặng về trường đang được khẳng định, hoặc nói hẹp hơn hẳn, hoặc (hai lần ở đây) **chính sản phẩm ở giai đoạn trước đã cố ý từ chối gán nghĩa**. |
| `SOURCE_PENDING` | Nguồn mà ruleset nêu tên **không ngã ngũ** về nội dung nghĩa, nên câu đang in dựa trên một lựa chọn chưa ai ghi lại. Khác với *status* `SOURCE_PENDING` của registry (giữ nghĩa lại hoàn toàn); ở đây nghĩa **đang được công bố** trên nền chưa ngã ngũ. |

---

## 3. Kết quả tổng hợp

| Nhãn | Số sao | Tỉ lệ |
| ---- | -----: | ----: |
| `SOURCE_SUPPORTED_SEMANTIC` | **27** | 39 % |
| `PRODUCT_ABSTRACTION_FROM_SOURCE` | **33** | 48 % |
| `PRODUCT_INTERPRETATION_ONLY` | **8** | 12 % |
| `SOURCE_PENDING` | **1** | 1 % |
| **Tổng** | **69** | 100 % |

Thêm **11 mệnh đề cấp câu** là product interpretation nằm **bên trong** những sao có nhãn tốt hơn
(§8). Đây là con số quan trọng nhất trong bảng này: nhãn cấp sao **giấu** chúng, vì một sao có thể
trừu tượng hoá rất trung thực ở `core` mà vẫn đặt một câu không có căn cứ vào vế `favourable`.

---

## 4. Bảy phát hiện cơ chế

Tất cả đều được tool tính lại mỗi lần chạy, nên không thể lệch khỏi code.

### P1 — Hai vế biểu hiện chưa từng được chiếu

```
placeholder ở core / favourable / difficult : 69 / 0 / 0  trên 69
sao có hai vế giống hệt nhau ở mọi trục     : 69/69
```

`AuxStar.core` viết ở **placeholder voice** ("lĩnh vực này…") và `substitute_noun` thay nó bằng danh
từ của trục. `favourable` và `difficult` **không có placeholder nào** — chúng viết ở giọng không chủ
ngữ ("học nhanh, viết và trình bày mạch lạc"). Nên phép chiếu chạy qua chúng mà không đổi gì, và đo
được: với cả 69 sao, hai vế **byte-identical** ở mọi trục.

Đây là điều đáng chú ý nhất về mặt kiến trúc, vì phần "cả hai mặt" chính là phần `__post_init__` bỏ
công bắt buộc (`INTERPRETABLE mà thiếu một trong hai mặt` → `RegistryError`). Registry ép phải có
hai mặt, rồi lớp chiếu để cả hai mặt đi thẳng vào mọi miền không qua kiểm tra nào.

### P2 — Override theo trục chỉ sửa một phần ba entry

```
override ngữ nghĩa theo trục : 34   (chỉ thay core: True)
```

`for_palace` khi gặp `by_axis[axis]` thì gán `core = override`, nhưng `favourable` và `difficult`
vẫn đi qua `_project()` với bản chung. Nên kể cả **Địa Kiếp @ Tật Ách** — sao được viết tay riêng
cho sức khoẻ — vẫn in ra vế thuận chung *"quen với việc làm lại, nên bền hơn sau mỗi lần hao"*, một
câu chưa từng được ai đọc lại dưới tư cách câu về sức khoẻ.

### P3 — Domain contract là no-op ở 4/5 trục

```
từ vựng chiều đóng                     : 20
trục có excluded_dimensions rỗng       : 4/5  [SELF, CAREER, WEALTH, FAMILY]
```

Chỉ `HEALTH` loại trừ gì đó (`KNOWLEDGE`, `RELATIONAL_STYLE`, `WORKING_STYLE`). Bốn trục còn lại
khai đủ cả 20 chiều là "liên quan". Mà cổng chiều trong `for_palace` chỉ đóng khi **toàn bộ** chiều
của sao nằm trong tập loại trừ — nên trên 4 trục nó **không thể** từ chối bất cứ sao nào. Giữa một
nghĩa nền và bốn miền, thứ duy nhất đứng chắn là một phép thay danh từ.

### P4 — Độ phân giải ngữ nghĩa: 35/69 sao trùng ô với sao khác

```
ô (dimensions, role) phân biệt : 49 cho 69 sao
sao trùng ô với sao khác       : 35
```

| Số sao | Ô | Các sao |
| -----: | - | ------- |
| 4 | `EXPRESSION_MODE+KNOWLEDGE / SUPPORT` | Văn Xương, Văn Khúc, Phượng Các, Tấu Thư |
| 3 | `EFFORT_COST+FRICTION / PRESSURE` | Đà La, Địa Kiếp, Kiếp Sát |
| 3 | `ATTACHMENT+CHANGE / PRESSURE` | **Địa Không, Thiên Không, Tử Phù** |
| 3 | `ENVIRONMENT+FRICTION / PRESSURE` | Quan Phù, Tuế Phá, Quan Phủ |
| 2 | `FRICTION+INITIATIVE / PRESSURE` | Kình Dương, Bạch Hổ |
| 2 | `ENVIRONMENT+KNOWLEDGE / SUPPORT` | Thiên Khôi, Thiên Quan |

Hàng thứ ba là hàng đáng lo. **Địa Không và Thiên Không là hai sao khác nhau trong doctrine** — một
là sát tinh cặp với Địa Kiếp, một là sao vòng Thái Tuế — nhưng ở đây chúng có cùng cặp chiều, cùng
role, cùng weight-band, và core gần như đồng nghĩa (*"có chỗ trống… không suy ra mất mát đã định
trước"* / *"có chỗ hẫng… không suy ra mất mát đã định trước"*). Ở tầng dữ liệu, sản phẩm **không
còn phân biệt được hai sao mà nguồn phân biệt.**

### P5 — Guard chống rò miền là guard từ vựng, không phải guard ngữ nghĩa

```
blocklist trục sức khoẻ           : 30 cụm
core được chiếu-danh-từ vào HEALTH : 45
trong đó bị dp.leaks() bắt         : 0
```

`FOREIGN_VOCABULARY[HEALTH]` là 30 cụm danh từ của miền khác (`tiền bạc`, `sự nghiệp`, `bạn đời`…).
Một câu **hoàn toàn thuộc miền công việc** vẫn qua được nếu nó không dùng đúng 30 cụm ấy. 45/45 câu
lọt. Ví dụ có thật, tất cả đang render:

| Sao | Câu in ra ở Tật Ách |
| --- | ------------------- |
| Quan Phù | *Nền sức khỏe hay vướng giấy tờ, quy định và lời ra tiếng vào* |
| Quan Phủ | *Nền sức khỏe dễ vướng phép tắc và chuyện phải phân xử đúng sai* |
| Phi Liêm | *Nền sức khỏe dễ vướng tiếng: chuyện của mình hay được bàn sau lưng* |
| Trực Phù | *Nền sức khỏe hay bị soi: phần mình làm dễ bị đặt vào chỗ phải trả lời* |
| Thai Phụ | *Nền sức khỏe có chỗ dựa về danh phận: tiếng nói của mình được đặt đúng chỗ hơn* |
| Phong Cáo | *Nền sức khỏe có phần được công bố: cái đã làm dễ được nói ra thành lời* |
| Quốc Ấn | *Nền sức khỏe có phần danh chính: tiếng nói có trọng lượng và vai giữ được* |
| Tam Thai | *Nền sức khỏe thường được nâng về mặt vị trí và hình ảnh, hơn mức phần thực đang có* |
| Bát Tọa | *Nền sức khỏe có chỗ ngồi vững, hợp với việc giữ một vị trí lâu dài* |
| Thiên Quan | *Nền sức khỏe hợp với khuôn khổ chính quy và dễ được đặt vào vai có trách nhiệm* |
| Thiên Trù | *Nền sức khỏe có phần đủ ăn đủ dùng: cái cần dùng thường xoay được* |

Và trên trục tài chính, cùng một cơ chế:

| Sao | Câu in ra ở Tài Bạch |
| --- | -------------------- |
| Văn Xương | *Tài chính đi bằng chữ nghĩa và quy củ… **học nhanh**, viết và trình bày mạch lạc* |
| Đào Hoa | *Tài chính có sức hút… tạo thiện cảm nhanh, **mở quan hệ dễ và được nhớ mặt*** |
| Quả Tú | *Tài chính có nét lặng: **giữ trong lòng** nhiều hơn là chia ra* |
| Hồng Loan | *Tài chính có nét vui và nét kết nối, thiên về **gắn bó** hơn là cạnh tranh* |

Chú ý các cụm in đậm: chúng nằm ở `favourable` / `difficult` — tức là ở phần **P1 nói là chưa từng
được chiếu**. P1 và P5 là cùng một lỗ hổng nhìn từ hai phía.

### P6 — Trường `doctrine` không mang thông tin nào

```
doctrine levels của 69 nghĩa đang công bố : {'DOCTRINE_COMMON': 69}
```

`DOCTRINE_LEVELS` có ba mức, và **cả 69 sao đang phát ngôn đều là `DOCTRINE_COMMON`**.
`DOCTRINE_CONTESTED` và `DOCTRINE_NONE` chỉ được dùng cho các sao **bị giữ lại**. Nên trường này
không phân biệt được gì trong tập đang nói — nó là hằng số đội lốt dữ liệu.

Điều này quan trọng vì có **hai trường hợp registry tự khai ngược lại chính trường đó**. `Ân Quang`
và `Thiên Quý` mang ghi chú:

> *"S2.7 chỉ chuẩn hóa tên mã cho Ân Quang / Thiên Quý và cố ý không gán nghĩa. Nghĩa ở đây được
> thêm sau, và được đánh dấu là product interpretation chứ không phải doctrine đã khóa nguồn."*

Ghi chú nói "product interpretation". Trường `doctrine` nói `DOCTRINE_COMMON`. Chỉ một trong hai
được máy đọc, và đó là cái sai.

### P7 — Role gần như là cột cát/hung

```
role đoán được từ cột cát/hung : 59/69
sao cát-mà-PRESSURE hoặc hung-mà-SUPPORT : 0
```

Docstring của module tuyên bố *"A star's job is not its column"*. Đo được: đúng với **10 sao**, và
cả 10 đều là `MODIFIER` (Thiên Mã, Đào Hoa, Hồng Loan, Hoa Cái, Thiên Diêu, Tam Thai, Bát Tọa, Thai
Phụ, Phong Cáo, Thái Tuế). **Không có sao nào cát-mà-PRESSURE, cũng không có sao nào
hung-mà-SUPPORT.** Nghĩa là role thêm thông tin **chỉ bằng cách khoét ra hạng mục thứ ba**; trong
phạm vi support/pressure nó là phát biểu lại cột đã công bố. Tuyên bố đúng, nhưng yếu hơn nhiều so
với cách nó được viết.

---

## 5. Hai điều kiện của doctrine đã biến mất, và cả hai đều có tên

Đây là hai chỗ mà nguồn nói **"tuỳ"** còn sản phẩm nói **"luôn luôn"**. Không phải lỗi ẩn — cả hai
đều có nguyên nhân đặt tên được.

### 5.1 Miếu / hãm — không có bảng để mà điều kiện

Doctrine đọc **Kình Dương, Đà La, Hỏa Tinh, Linh Tinh** rất khác nhau tuỳ vị trí: miếu ở tứ mộ
(Thìn Tuất Sửu Mùi) với Kình–Đà, miếu ở Dần Ngọ Tuất với Hỏa–Linh. Ở miếu, mặt thuận (quyết đoán,
uy mãnh, phát nhanh) là mặt được nhấn; ở hãm thì gần như chỉ còn mặt hại.

`aux_stars.py` phát ngôn **một nghĩa toàn cục**, và đó **không phải là một thiếu sót có thể vá tại
chỗ**: bảng độ sáng trong `tuvi.py` (`BRIGHTNESS_TABLE_ID`) chỉ có **14 chính tinh**. Engine không
có dữ liệu miếu/hãm cho phụ tinh, nên registry không thể điều kiện hoá kể cả khi muốn.

**Hệ quả cần biết:** vế `favourable` của Kình Dương, Đà La, Hỏa Tinh, Linh Tinh hiện đang được in
**vô điều kiện** cho một mệnh đề mà nguồn chỉ cấp **có điều kiện**. Đó là bốn câu, và đã có mặt
trong §8.

### 5.2 Giới tính — Cô Thần / Quả Tú

Trong nguồn Việt ngữ, **Cô Thần luận chủ yếu cho nam mệnh, Quả Tú cho nữ mệnh**. Registry đặt cả
hai làm `PRESSURE` toàn cục, không có điều kiện giới tính nào. Khác với miếu/hãm, dữ liệu ở đây
**engine có sẵn** (giới tính là input của lá số). Đây là điều kiện duy nhất bị bỏ mà không có lý do
kỹ thuật.

---

## 6. Bảng audit — 69 sao

Cột **"Mệnh đề nguồn"** viết theo cách **nguồn** phát biểu (sự việc / trường nghĩa), **không** phải
theo cách sản phẩm trừu tượng hoá. Chỗ hai cột giống nhau, chính sự giống nhau đó là kết luận.

Ký hiệu: **SS** = `SOURCE_SUPPORTED_SEMANTIC` · **PA** = `PRODUCT_ABSTRACTION_FROM_SOURCE` ·
**PI** = `PRODUCT_INTERPRETATION_ONLY` · **SP** = `SOURCE_PENDING`.

### 6.1 Trợ tinh và sát tinh (14)

| Sao | Nhãn | Mệnh đề nguồn | Chiều sản phẩm | Ghi chú fidelity |
| --- | :--: | ------------- | -------------- | ---------------- |
| Lộc Tồn | **SS** | Lộc được giữ lại, tích trữ; bảo thủ, dè sẻn, đơn thủ | `RESOURCE+STABILITY` | Bám sát chữ "tồn". Mất dữ kiện cấu trúc: Lộc Tồn **luôn bị Kình–Đà giáp** — registry không có luật cặp để nói |
| Kình Dương | **PA** | Hình thương, cương liệt, tranh chấp, thương tật | `FRICTION+INITIATIVE` | Nâng sự việc → cách thức, boundary chặn đúng. **Mất điều kiện miếu/hãm** (§5.1) |
| Đà La | **SS** | Trì trệ, dây dưa, kéo dài, ám hại ngầm | `FRICTION+EFFORT_COST` | "Vướng ở khúc giữa" đúng chữ. Vế thuận là của sản phẩm (§8) |
| Văn Xương | **SS** | Văn bài, khoa giáp, giấy tờ, quy củ chữ nghĩa | `KNOWLEDGE+EXPRESSION` | Cặp Xương–Khúc là cặp **duy nhất** mà phân biệt của sản phẩm trùng phân biệt của nguồn |
| Văn Khúc | **SS** | Tài hoa, khẩu tài, nghệ thuật, ứng đối | `EXPRESSION+KNOWLEDGE` | Như trên |
| Tả Phụ | **PA** | Phụ tá, trợ lực, có người giúp | `RELATIONAL+RESOURCE` | Nghĩa nền là doctrine; **differentiator Tả≠Hữu là của sản phẩm** (TRACE-3) |
| Hữu Bật | **PA** | Phụ tá, trợ lực, có người giúp — **cùng trường nghĩa với Tả Phụ** | `RELATIONAL+ADAPTATION` | "Nhờ cách thu xếp mềm" không có căn cứ riêng |
| Thiên Khôi | **PA** | Quý nhân (dương quý), được người trên nâng đỡ | `ENVIRONMENT+KNOWLEDGE` | Nghĩa quý nhân là doctrine; phân biệt "trợ duyên từ bên trên" là của sản phẩm |
| Thiên Việt | **PA** | Quý nhân (âm quý) — **cùng trường nghĩa với Thiên Khôi** | `ENVIRONMENT+ADAPTATION` | Nguồn phân biệt Khôi/Việt theo **âm–dương / ngày–đêm**, không theo "chủ đích vs bất ngờ" (TRACE-3) |
| Địa Không | **PA** | Hư không, mưu sự bất thành | `CHANGE+ATTACHMENT` | Core tốt. **Vế thuận đọc lại 空 theo nghĩa buông chấp** — không có trong Tử Vi (TRACE-1) |
| Địa Kiếp | **PA** | Kiếp đoạt, hao tán, mất trên đường | `EFFORT_COST+FRICTION` | Core bám sát. Nguồn phát ngôn mạnh nhất về **cặp** Không–Kiếp; registry công bố hai đơn tinh độc lập |
| Hỏa Tinh | **SS** | Bạo phát bạo tàn, tính nóng | `INITIATIVE+ENERGY` | Gần như bản dịch. Mất cách **Hỏa/Linh + Tham Lang** — nội dung nặng ký nhất của nguồn về hai sao này |
| Linh Tinh | **SS** | Âm hoả, ngấm ngầm, âm ỉ | `INNER_STABILITY+FRICTION` | Phân biệt Hoả hiển / Linh ám giữ đúng |
| Thiên Mã | **PA** | Dịch mã: di chuyển, bôn ba, xuất ngoại | `CHANGE+ADAPTATION` | Cố ý bỏ vế cụ thể nhất — **hướng thận trọng, nên giữ**. Có mâu thuẫn nhỏ: core nói "đổi chỗ", boundary phủ định "chuyển chỗ ở" (TRACE-4) |

### 6.2 Phụ tinh (31)

| Sao | Nhãn | Mệnh đề nguồn | Chiều sản phẩm | Ghi chú fidelity |
| --- | :--: | ------------- | -------------- | ---------------- |
| Đào Hoa | **SS** | Sức hút, duyên; trong nguồn gắn với chuyện nam nữ | `RELATIONAL+EXPRESSION` | Trừu tượng hoá đúng, boundary chặn đúng. **Override trục CAREER là mệnh đề mới** (§8) |
| Hồng Loan | **PA** | Hỷ sự, hôn nhân, duyên kết hợp | `RELATIONAL+PHASE` | Bỏ vế sự kiện; phần còn lại mỏng tới mức khó phân biệt với Thiên Hỷ |
| Thiên Hỷ | **PI** | Tin vui, hỷ sự — trong nguồn là **dấu hiệu sự kiện**, không phải nét tính | `PHASE+EXPRESSION` | Sản phẩm đọc thành "khả năng hồi lại tinh thần". Đó là **một sao mới**, không phải trừu tượng hoá sao cũ |
| Thiên Khốc | **PA** | Khóc lóc, bi ai | `INNER_STABILITY+EXPRESSION` | Nâng lên sắc thái, boundary chặn tang sự. Đúng hướng |
| Thiên Hư | **PA** | Hư hao, trống rỗng, không thực | `STABILITY+INNER_STABILITY` | Core hợp lý; vế thuận "ít tự mãn" là suy luận đạo đức của sản phẩm (§8) |
| Cô Thần | **PA** | Cô đơn, hình khắc lục thân — **chủ yếu luận cho nam mệnh** | `RELATIONAL+ATTACHMENT` | **Điều kiện giới tính bị bỏ** (§5.2) |
| Quả Tú | **PA** | Cô quả — **chủ yếu luận cho nữ mệnh** | `RELATIONAL+INNER_STABILITY` | Như trên |
| Long Trì | **PA** | Quý hiển, thanh cao, khoa danh (cặp Phượng Các) | `EXPRESSION+ENVIRONMENT` | "Nề nếp, đàng hoàng" là **hạ mức** của quý hiển — an toàn hơn nguồn |
| Phượng Các | **PA** | Văn vẻ, dung mạo, khoa giáp (cặp Long Trì) | `EXPRESSION+KNOWLEDGE` | Cặp bị tách thành hai đơn tinh |
| Hoa Cái | **PA** | Tôn quý nhưng cô cao, khác số đông | `EXPRESSION+ATTENTION` | Giữ được **cả hai vế quý và cô** — một trong những abstraction sát nhất |
| Kiếp Sát | **PA** | Tai ương đến đột ngột, bị cướp đoạt | `FRICTION+EFFORT_COST` | "Độ đột ngột" đúng hướng; vế thuận là của sản phẩm (§8) |
| Phá Toái | **PA** | Phá vỡ vụn vặt | `STABILITY+FRICTION` | "Độ vụn" bám sát chữ "toái" |
| Thiên Đức | **SS** | Giải trừ, che chở, làm nhẹ tai ách | `INNER_STABILITY+ENVIRONMENT` | Boundary "không phải bảo đảm" đúng mức nguồn tự đặt cho nhóm giải thần |
| Nguyệt Đức | **PA** | Cùng nhóm giải trừ với Thiên Đức, phần âm | `INNER_STABILITY+RELATIONAL` | Vế "nét hiền / được người nương tay" thêm màu quan hệ mà nguồn không nói |
| Thiên Hình | **SS** | Hình pháp, kỷ luật, ranh giới cứng; hợp nghề luật – y – quân | `FRICTION+DECISION` | Bám sát. Nhưng vế "hợp nghề" của nguồn là mệnh đề **theo cung**, registry chỉ có role toàn cục (§9) |
| Thiên Diêu | **PA** | Dâm dật, đa tình, xảo mị | `RELATIONAL+EXPRESSION` | Hạ mạnh xuống "mềm, khéo". **Ví dụ tốt của trừu tượng hoá làm yếu, không làm mạnh** |
| Thiên Y | **SS** | Y dược, thuốc thang, được chữa | `ADAPTATION+INNER_STABILITY` | Boundary chặn kết luận y khoa — bắt buộc và đã có |
| Thiên Giải | **SS** | Giải trừ tai ách | `ADAPTATION+FRICTION` | — |
| Địa Giải | **SS** | Giải trừ tai ách từ phía hoàn cảnh | `ADAPTATION+ENVIRONMENT` | Ba sao Giải cùng một trường nghĩa; sản phẩm tách ba nét mà nguồn không tách |
| Giải Thần | **SS** | Giải trừ tai ách | `ADAPTATION+INNER_STABILITY` | Như trên |
| Tam Thai | **PI** | Cùng Bát Tọa **làm tăng** vẻ quý hiển, đài các | `EXPRESSION+ENVIRONMENT` | Nguồn nói **NÂNG**. Sản phẩm nói "được nâng **hơn mức phần thực đang có**" + "phải gồng để theo cho kịp". Vế "hơn mức thực" là **mệnh đề mới** (TRACE-5) |
| Bát Tọa | **PA** | Cùng Tam Thai tăng quý hiển; "tọa" = chỗ ngồi | `STABILITY+ENVIRONMENT` | "Bền chỗ" bám mặt chữ, chấp nhận được |
| Ân Quang | **PI** | Ân điển, được ban thưởng (cặp Thiên Quý) | `ENVIRONMENT+RELATIONAL` | **Registry tự khai**: S2.7 cố ý không gán nghĩa, nghĩa hiện tại thêm sau. Nhưng `doctrine` vẫn ghi `DOCTRINE_COMMON` (P6) |
| Thiên Quý | **PI** | Quý nhân ban ơn (cặp Ân Quang) | `ENVIRONMENT+RELATIONAL` | Như Ân Quang, cùng ghi chú, cùng mâu thuẫn |
| Thiên Quan | **PA** | Thiên Quan quý nhân: chức quyền, được cất nhắc | `ENVIRONMENT+KNOWLEDGE` | "Hợp khuôn khổ chính quy" là hạ mức; boundary chặn chức vị. Đúng mức |
| Thiên Phúc | **PA** | Thiên Phúc quý nhân: phúc lộc, giải nạn | `INNER_STABILITY+RESOURCE` | "Nền dày ngầm" hợp lý |
| Thiên Trù | **SS** | Bếp núc, lộc ăn, đủ ăn đủ dùng | `RESOURCE+ENVIRONMENT` | Bám mặt chữ |
| Thai Phụ | **PA** | Cùng Phong Cáo tăng khoa danh, chức phẩm | `KNOWLEDGE+EXPRESSION` | "Chỗ dựa về danh phận" là hạ mức hợp lý |
| Phong Cáo | **PA** | Sắc phong, được công bố (cặp Thai Phụ) | `EXPRESSION+ENVIRONMENT` | "Được nêu tên" bám sát |
| Thiên Không | **SP** | **Nguồn chia hai hướng**: "hư không, thành bại chớp nhoáng" vs "hư ảo, xảo trá"; vị trí an cũng có dị bản | `CHANGE+ATTACHMENT` | **Trường hợp duy nhất** trong 69 sao mà nghĩa được công bố trên nền chưa ngã ngũ, và vẫn đánh `DOCTRINE_COMMON`. Lại trùng trọn ô nghĩa với Địa Không (P4) |
| Quốc Ấn | **SS** | Ấn tín, quyền chức, chính danh | `SELF_DIRECTION+ENVIRONMENT` | Bám sát; boundary chặn chức vị |

### 6.3 Vòng Thái Tuế (12)

| Sao | Nhãn | Mệnh đề nguồn | Chiều sản phẩm | Ghi chú fidelity |
| --- | :--: | ------------- | -------------- | ---------------- |
| Thái Tuế | **SS** | Chính danh, phải lên tiếng, khẩu thiệt, quan phi | `EXPRESSION+FRICTION` | Giữ **cả hai vế** chính danh và lời qua tiếng lại — hai vế nguồn luôn đi cùng |
| Thiếu Dương | **PI** | Nguồn Việt ngữ **hầu như không gán nội dung riêng** ở mức bản mệnh | `INITIATIVE+PHASE` | "Nét sáng, hợp mở đầu" do sản phẩm cấp |
| Tang Môn | **PA** | Tang chế, buồn thương | `INNER_STABILITY+PHASE` | Nâng lên sắc thái, boundary chặn tang sự |
| Thiếu Âm | **PI** | Như Thiếu Dương — gần như không có nội dung riêng | `STABILITY+INNER_STABILITY` | "Đi kín và chậm" do sản phẩm cấp |
| Quan Phù | **SS** | Quan phi, kiện tụng, vướng cửa quan | `FRICTION+ENVIRONMENT` | Bám sát — và **chính vì thế** phép chiếu sang trục sức khoẻ hỏng nặng nhất ở đây (TRACE-2) |
| Tử Phù | **PI** | Nội dung mỏng và không thống nhất trong nguồn | `CHANGE+ATTACHMENT` | "Nhịp khép lại" do sản phẩm cấp. Trùng ô với Địa Không / Thiên Không |
| Tuế Phá | **PA** | Xung Thái Tuế: nghịch với năm, bất hoà với hoàn cảnh chung | `ENVIRONMENT+FRICTION` | "Lệch pha với bên ngoài" là bản dịch khá sát |
| Long Đức | **SS** | Giải trừ, gặp lành | `INNER_STABILITY+ENVIRONMENT` | — |
| Bạch Hổ | **PA** | Tang thương, tai nạn, huyết quang — **sao sự kiện nặng** | `FRICTION+INITIATIVE` | Nâng thành "cường độ của việc", boundary chặn tai nạn. **Cần thiết về an toàn, và là khoảng cách xa nhất** giữa điều nguồn nói và điều sản phẩm in |
| Phúc Đức (TT) | **SS** | Phúc, được đỡ, giải trừ | `INNER_STABILITY+RESOURCE` | — |
| Điếu Khách | **PA** | Khách viếng tang, thị phi từ bên ngoài | `RELATIONAL+ENVIRONMENT` | Giữ vế thị phi, bỏ vế tang — hợp lý |
| Trực Phù | **PI** | Nội dung mỏng; thường chỉ nêu ở mức thị phi | `ENVIRONMENT+EXPRESSION` | "Bị soi, phải trả lời" do sản phẩm cấp |

### 6.4 Vòng Bác Sĩ (12)

| Sao | Nhãn | Mệnh đề nguồn | Chiều sản phẩm | Ghi chú fidelity |
| --- | :--: | ------------- | -------------- | ---------------- |
| Bác Sĩ | **SS** | Thông minh, học vấn, hiểu biết bài bản | `KNOWLEDGE+WORKING_STYLE` | — |
| Lực Sĩ | **SS** | Sức lực, quyền lực, gánh vác | `INITIATIVE+ENERGY` | — |
| Thanh Long | **PA** | Hỷ khí, cát khánh, thăng tiến | `PHASE+INITIATIVE` | "Đang có đà" là hạ mức của "thăng tiến" — an toàn |
| Tiểu Hao | **SS** | Hao nhỏ, mất vặt | `RESOURCE+EFFORT_COST` | Bám mặt chữ |
| Tướng Quân | **SS** | Uy mãnh, chủ động, cầm quân | `INITIATIVE+SELF_DIRECTION` | — |
| Tấu Thư | **SS** | Văn thư, tấu trình, trình bày bằng giấy tờ | `EXPRESSION+KNOWLEDGE` | — |
| Phi Liêm | **SS** | Thị phi, bị nói sau lưng, khẩu thiệt | `ENVIRONMENT+RELATIONAL` | Bám sát — và vì thế phép chiếu sang sức khoẻ vô nghĩa (P5) |
| Hỷ Thần | **PA** | Hỷ khí, tin vui | `PHASE+INNER_STABILITY` | Trùng gần hết ô nghĩa với Thiên Hỷ |
| Bệnh Phù | **PA** | Bệnh tật, ốm đau | `ENERGY+STABILITY` | Chuyển "bệnh" → "chỗ yếu lặp lại", chặn kết luận y khoa. **Abstraction bắt buộc theo `product_safety`, và là ví dụ mẫu mực** |
| Đại Hao | **SS** | Hao lớn, phá tán theo đợt | `RESOURCE+CHANGE` | — |
| Phục Binh | **PA** | Quân mai phục — **kẻ ngầm hãm hại**, tiểu nhân ám toán | `ENVIRONMENT+ATTENTION` | **Đổi chủ thể**: nguồn nói về **một người**; sản phẩm nói về **tính chất thông tin** của hoàn cảnh (TRACE-6) |
| Quan Phủ | **SS** | Quan phi, kiện tụng, phải phân xử | `FRICTION+ENVIRONMENT` | Bám sát; cùng vấn đề chiếu trục sức khoẻ như Quan Phù |

---

## 7. BEFORE / AFTER — sáu vết ngữ nghĩa

Mỗi vết đi theo đúng ba nhịp: **nguồn nói gì → registry viết gì → người đọc thấy gì**. Câu ở nhịp
thứ ba được lấy ra từ code đang chạy, không phải viết lại.

### TRACE-1 — Địa Không: mặt thuận không có trong nguồn

```
BEFORE (doctrine)   Địa Không: hư không, mưu sự bất thành — tính toán không thành hiện thực.
                    Nguồn KHÔNG cấp cho Địa Không một mặt thuận ở mức toàn cục.

AFTER  (core)       "lĩnh vực này có chỗ trống: điều tưởng nắm chắc lại tuột, và ý nghĩ thường
                     đi trước thực tế"                                        → trung thực ✔

AFTER  (favourable) "nhìn thoáng, ít bám chấp, dám nghĩ khác và dám bỏ cái đã cũ"
                                                                              → VƯỢT NGUỒN ✘
```

Vế thuận đọc chữ 空 theo nghĩa **buông chấp của nhà Phật**, không theo nghĩa **hư không / bất thành
của Tử Vi**. Đây là một mệnh đề tích cực về tính cách, phát ngôn vô điều kiện, cho một sát tinh.
Và vì P1, **câu này in nguyên văn ở cả năm trục** — kể cả trục sức khoẻ, nơi Địa Không đã được viết
tay riêng một core khác.

### TRACE-2 — Quan Phù: nghĩa nền đúng, miền đích sai

```
BEFORE (doctrine)   Quan Phù: quan phi, kiện tụng, vướng cửa quan và giấy tờ.

AFTER  (core)       "lĩnh vực này hay vướng giấy tờ, quy định và lời ra tiếng vào"   → trung thực ✔

AFTER  (@ Quan Lộc) "Công việc hay vướng giấy tờ, quy định và lời ra tiếng vào"      → hợp lý ✔

AFTER  (@ Tật Ách)  "Nền sức khỏe hay vướng giấy tờ, quy định và lời ra tiếng vào"   → VÔ NGHĨA ✘
```

Không có bước nào ở đây sai *một cách cục bộ*. Doctrine đúng, core đúng, phép thay danh từ chạy
đúng như thiết kế, `dp.leaks()` trả về rỗng đúng như nó được viết. Câu cuối vẫn là câu không ai đọc
được, vì **thứ được chiếu là một danh từ chứ không phải một mệnh đề**.

### TRACE-3 — Khôi/Việt và Tả/Hữu: phân biệt do sản phẩm đặt ra

```
BEFORE (doctrine)   Thiên Khôi = dương quý nhân, Thiên Việt = âm quý nhân.
                    Phân biệt của nguồn là ÂM–DƯƠNG và NGÀY–ĐÊM. Trường nghĩa là MỘT.

AFTER  (Khôi)       "hay gặp trợ duyên từ bên trên: người đi trước hoặc cơ hội tới đúng lúc"
AFTER  (Việt)       "có cửa mở bất ngờ: lối đi hay tới từ chỗ không tính trước"
                                              → hai trường nghĩa KHÁC NHAU do sản phẩm tạo ✘

BEFORE (doctrine)   Tả Phụ và Hữu Bật: phụ tá, trợ lực. Cũng là MỘT trường nghĩa.

AFTER  (Tả)         "thường có người đứng bên cạnh gánh bớt một phần việc"
AFTER  (Hữu)        "xoay xở được nhờ người bên cạnh và nhờ cách thu xếp mềm"
                                              → differentiator "thu xếp mềm" là sản phẩm ✘
```

Đối chiếu: **Xương/Khúc là cặp duy nhất** mà nguồn *thật sự* phân biệt (văn bài vs khẩu tài), và ở
đó sản phẩm phân biệt đúng. Nên đây không phải thói quen chung — nó là hai lần suy ra một phân biệt
không có, và một lần giữ đúng một phân biệt có thật.

### TRACE-4 — Thiên Mã: hướng đúng, còn một mâu thuẫn nhỏ

```
BEFORE (doctrine)   Thiên Mã (dịch mã): di chuyển, bôn ba, XUẤT NGOẠI, đổi chỗ ở.

AFTER  (core)       "lĩnh vực này ưa động: ĐỔI CHỖ, đổi việc hoặc đổi nhịp thì thông hơn ngồi yên"
AFTER  (boundary)   "không suy ra việc xuất ngoại hay CHUYỂN CHỖ Ở"
```

Bỏ vế cụ thể nhất của nguồn là **quyết định đúng** và nên giữ. Nhưng core vẫn giữ chữ "đổi chỗ"
trong khi boundary phủ định "chuyển chỗ ở", nên một người đọc kỹ sẽ thấy hai câu cãi nhau. Đây là
lỗi **diễn đạt**, không phải lỗi provenance — sửa bằng cách đổi "đổi chỗ" thành "đổi môi trường"
là hết, và nó không đụng vào nghĩa.

### TRACE-5 — Tam Thai: từ "nâng" thành "thổi phồng"

```
BEFORE (doctrine)   Tam Thai (cùng Bát Tọa): LÀM TĂNG vẻ quý hiển, đài các.

AFTER  (core)       "thường được nâng về mặt vị trí và hình ảnh, HƠN MỨC PHẦN THỰC ĐANG CÓ"
AFTER  (difficult)  "dễ bị ĐẶT CAO HƠN THỰC LỰC, nên phải gồng để theo cho kịp"
```

Nguồn nói **nâng**. Sản phẩm nói **nâng quá thực chất**, và rồi rút ra một hệ quả tâm lý ("phải
gồng"). Cả hai vế in đậm đều là mệnh đề mới. Đây là ví dụ rõ nhất trong 69 sao của việc **thêm một
tầng suy diễn lên trên một trừu tượng hoá** — và vì Tam Thai là `MODIFIER` toàn cục, câu đó xuất
hiện ở mọi cung nó rơi vào.

### TRACE-6 — Phục Binh: đổi chủ ngữ, không phải đổi độ trừu tượng

```
BEFORE (doctrine)   Phục Binh: quân mai phục — MỘT NGƯỜI ngầm hãm hại, tiểu nhân ám toán.
                    Chủ thể của mệnh đề là NGƯỜI.

AFTER  (core)       "lĩnh vực này có phần ngầm: ĐIỀU đáng chú ý không nằm ở chỗ nhìn thấy"
                    Chủ thể của mệnh đề là THÔNG TIN.                  → ĐỔI CHỦ THỂ ✘

AFTER  (boundary)   "không suy ra việc bị phản bội"                    → trung thực ✔

AFTER  (@ Tài Bạch) "Tài chính có phần chưa lộ: khoản đáng chú ý thường là khoản không nằm trong
                     bảng đang nhìn"                                   → MỆNH ĐỀ MỚI ✘
```

Boundary ở đây rất trung thực và nên giữ. Nhưng nó chặn một suy luận mà **core đã không còn đưa ra
nữa**: core đã lặng lẽ chuyển từ "có kẻ hại mình" sang "hoàn cảnh có phần chưa lộ". Đó là hai mệnh
đề khác nhau, không phải hai mức trừu tượng của một mệnh đề. Và override trục tài chính đi thêm một
bước nữa, thành một phát biểu về **kế toán** mà không nguồn nào nói.

---

## 8. Danh sách dứt khoát: câu nào là product interpretation chưa đủ căn cứ

Đây là câu trả lời trực tiếp cho *"câu nào hiện là product interpretation hợp lý nhưng chưa đủ căn
cứ để coi là doctrine-backed"*. **Tất cả đều hợp lý. Không câu nào bảo vệ được bằng cách chỉ vào
sách.**

### 8.1 Cấp sao — 8 sao mà toàn bộ nghĩa là product interpretation

| Sao | Vì sao |
| --- | ------ |
| Thiên Hỷ | Nguồn là **dấu hiệu sự kiện** (tin vui); sản phẩm đọc thành nét tính "hồi lại tinh thần" |
| Tam Thai | Nguồn nói "nâng"; sản phẩm nói "nâng **hơn mức thực**" |
| Ân Quang | **Registry tự khai** là product interpretation; S2.7 đã cố ý từ chối gán nghĩa |
| Thiên Quý | Như Ân Quang |
| Thiếu Dương | Nguồn hầu như không gán nội dung ở mức bản mệnh |
| Thiếu Âm | Như Thiếu Dương |
| Tử Phù | Nội dung mỏng và không thống nhất trong nguồn |
| Trực Phù | Như Tử Phù |

### 8.2 Cấp câu — 11 mệnh đề nằm trong những sao có nhãn tốt hơn

| Sao | Trường | Câu |
| --- | ------ | --- |
| Địa Không | `favourable` | *"nhìn thoáng, ít bám chấp, dám nghĩ khác"* — đọc 空 theo nghĩa buông chấp |
| Địa Kiếp | `favourable` | *"quen với việc làm lại, nên bền hơn sau mỗi lần hao"* — resilience framing |
| Kình Dương | `favourable` | *"quyết đoán, dám cắt phần thừa"* — nguồn có, nhưng **điều kiện theo miếu/hãm** |
| Đà La | `favourable` | *"chịu được việc dai, ít bỏ dở giữa chừng"* — nguồn gần như không cho Đà La mặt thuận |
| Kiếp Sát | `favourable` | *"phản ứng nhanh khi bị đặt vào thế bất ngờ"* |
| Thiên Hư | `favourable` | *"biết mình còn thiếu, nên ít khi tự mãn"* — suy luận đạo đức |
| Đào Hoa | `by_axis[CAREER]` | *"cửa vào thường tới qua người chứ không qua hồ sơ"* — mệnh đề về cơ chế tuyển dụng |
| Phục Binh | `by_axis[WEALTH]` | *"khoản đáng chú ý thường là khoản không nằm trong bảng đang nhìn"* — mệnh đề về kế toán |
| Tam Thai | `core` | *"hơn mức phần thực đang có"* |
| Thiên Việt | `core` | *"cửa mở bất ngờ / gặp may đúng lúc"* — differentiator Khôi/Việt |
| Hữu Bật | `core` | *"nhờ cách thu xếp mềm"* — differentiator Tả/Hữu |

**Có một khuôn mẫu**, và nó đáng chú ý hơn từng dòng riêng lẻ: **6 trong 11 mệnh đề nằm ở vế
`favourable` của một sát tinh.** `__post_init__` bắt buộc mọi sao `INTERPRETABLE` phải khai đủ hai
mặt (`thiếu một trong hai mặt` → `RegistryError`). Với sát tinh, nguồn thường **chỉ có một mặt**.
Ràng buộc đó — vốn đúng về mặt sản phẩm, vì "một cát tinh không có giá và một sát tinh không có ích
là hai nửa của cùng một lỗi" — **đang tạo áp lực cấu trúc buộc phải viết ra một vế mà nguồn không
cấp**. Đó không phải mười một lỗi rời rạc; đó là một quy tắc thiết kế sinh ra chúng.

---

## 9. Role nên là toàn cục hay đổi theo domain?

**Trả lời ngắn: bốn `ROLES` hiện tại nên giữ toàn cục. Điều thực sự thiếu không phải role theo
domain — mà là role theo *vị trí*, và nó là một câu hỏi khác.**

Ba lý do, theo thứ tự sức nặng.

**1. Role đang làm rất ít việc, nên đổi nó theo miền là làm phức tạp một thứ chưa dùng hết.** P7:
role đoán được từ cột cát/hung ở **59/69 sao**, và **không có sao nào** cát-mà-PRESSURE hay
hung-mà-SUPPORT. Trước khi cho role năm biến thể theo trục, việc rẻ hơn nhiều là dùng hết dải hiện
có.

**2. Vẫn có những chỗ nguồn thực sự đổi vai theo cung** — và chúng có thật:

| Sao | Role hiện tại | Nguồn đọc khác ở đâu |
| --- | ------------- | -------------------- |
| Thiên Hình | `PRESSURE` | Ở **Quan Lộc**, nguồn đọc là **lợi** cho nghề luật – y – quân. Vai thực tế là SUPPORT |
| Thiên Mã | `MODIFIER` | Ở **Thiên Di** là thuận; ở **Điền Trạch** là bất an ("nhà cửa không yên"). Vai đảo dấu |
| Đào Hoa | `MODIFIER` | Ở **Phu Thê** nguồn đọc nghiêng về áp lực; ở **Quan Lộc / Thiên Di** nghiêng về trợ lực |
| Lộc Tồn | `SUPPORT` | Ở **Mệnh**, nguồn kèm luôn vế cô độc, bảo thủ — một thành phần PRESSURE |
| Cô Thần / Quả Tú | `PRESSURE` | Ở **Phúc Đức**, nguồn đọc gần với trung tính hơn là áp lực |

**3. Nhưng cơ chế để diễn đạt điều đó thì đã có sẵn, và nó không phải role.** `by_axis` đã cho phép
đổi *nội dung* theo trục, kể cả **từ chối hẳn** bằng `None`. Năm trường hợp trên đều diễn đạt được
bằng `by_axis` mà không cần đụng vào `ROLES`, `ROLE_READING_ORDER`, hay khẳng định
`no auxiliary role is a core role`.

**Điều thực sự thiếu là điều kiện theo *vị trí*, không theo *miền*** (§5.1): nguồn đổi vai của Kình,
Đà, Hoả, Linh theo **miếu/hãm**, và engine không có bảng độ sáng cho phụ tinh nên không thể diễn
đạt. Đó là một hạn chế dữ liệu có tên, không phải một lựa chọn thiết kế sai — và nó là câu hỏi
đứng trước câu hỏi role rất xa.

---

## 10. Khuyến nghị, xếp theo tỉ lệ giá trị trên rủi ro

**Không thay đổi nào dưới đây được thực hiện. Dừng để review, đúng yêu cầu.**

| # | Việc | Vì sao | Rủi ro |
| - | ---- | ------ | ------ |
| 1 | **Chiếu hoặc giữ lại `favourable` / `difficult`, đừng để chúng đi thẳng.** Hoặc viết chúng ở placeholder voice, hoặc cho `by_axis` ghi đè cả ba trường, hoặc giữ lại khi không chiếu được | P1 + P2: **hai phần ba mỗi lượt đọc chưa từng được chiếu**, và 45 câu đang sai miền vì thế | Thấp — cơ chế đã có, chỉ chưa áp cho hai trường |
| 2 | **Thêm guard ngữ nghĩa cho phép chiếu, không chỉ guard từ vựng.** Cách rẻ nhất: khai `by_axis[axis] = None` cho những sao mà nghĩa nền thuộc trọn về một miền khác | P5: 45/45 lọt, `dp.leaks()` bắt 0. Đây là danh sách hữu hạn và đã có sẵn ở bảng §P5 | Thấp — chỉ thêm `None`, không viết nghĩa mới |
| 3 | **Cho `doctrine` mang thông tin, hoặc bỏ nó.** Ít nhất: hạ Ân Quang / Thiên Quý xuống mức đúng với ghi chú của chính chúng, và Thiên Không xuống `DOCTRINE_CONTESTED` | P6: 69/69 là `DOCTRINE_COMMON`; hai sao có ghi chú **mâu thuẫn với chính trường đó** | Rất thấp |
| 4 | **Xem lại 11 mệnh đề ở §8.2** — nhất là 6 vế `favourable` của sát tinh | Ràng buộc "phải đủ hai mặt" đang **sinh ra** chúng; đây là quyết định sản phẩm, không phải lỗi | Trung bình — chạm vào một ràng buộc cố ý |
| 5 | **Điều kiện giới tính cho Cô Thần / Quả Tú** | §5.2: dữ liệu engine **đã có**, đây là điều kiện duy nhất bị bỏ mà không có lý do kỹ thuật | Thấp |
| 6 | **Phân biệt lại Địa Không / Thiên Không / Tử Phù, hoặc gộp lại một cách có chủ ý** | P4: ba sao một ô. Nguồn phân biệt, sản phẩm thì không | Trung bình |
| 7 | **Sửa mâu thuẫn "đổi chỗ" ↔ "chuyển chỗ ở" của Thiên Mã** | TRACE-4 — lỗi diễn đạt thuần tuý | Rất thấp |
| 8 | **Ghi lại rằng miếu/hãm không áp dụng được cho phụ tinh, và vì sao** | §5.1: hạn chế dữ liệu có thật, hiện không được nêu ở đâu | Rất thấp — chỉ là tài liệu |

---

## 11. Audit này **không** làm gì

- **Không sửa registry.** Không sao, không nghĩa, không role, không boundary, không status, không
  weight nào bị đổi. `REGISTRY_VERSION` giữ nguyên `FR_AUX_STAR_REGISTRY_v1.0`.
- **Không source-lock.** Không trang, không ấn bản nào được ghim. Đề bài đã cho phép, và ghim một
  trang mà không cầm sách trong tay còn tệ hơn không ghim. `sources.REVIEW_SOURCE_PENDING` vẫn là
  trạng thái đúng của mọi attribution ở đây.
- **Không mở Đại vận / Lưu niên.**
- **Không thêm luật tương tác.** Chỗ nào audit nhắc tới cặp (Không–Kiếp, Hoả/Linh–Tham Lang,
  Lộc Tồn–Kình/Đà, Long Trì–Phượng Các, Thai Phụ–Phong Cáo) là để ghi nhận **điều nguồn nói mà
  registry cố ý không nói**, không phải để đề nghị thêm.
- **Không tự nhận là đã đối chiếu từng câu với sách.** Cột "Mệnh đề nguồn" là **trường nghĩa
  chung** mà nguồn Việt ngữ cổ điển dạy về sao đó, viết bởi người review. Nó đủ để phân biệt bốn
  nhãn, và **không** đủ để đóng dấu `VERIFIED` cho bất cứ sao nào. Sao duy nhất được nâng lên
  `SOURCE_SUPPORTED_SEMANTIC` là sao mà khoảng cách tới nguồn nhỏ tới mức không cần trang sách mới
  thấy được.
