# Fate Reader — Auxiliary Star Semantic Fidelity, v1.1

**Ngày:** 2026-08-22 · **Registry:** `FR_AUX_STAR_REGISTRY_v1.0` → **`FR_AUX_STAR_REGISTRY_v1.1`** ·
**Trả lời:** [`FR_AUX_STAR_PROVENANCE_AUDIT_v1`](./aux_star_semantic_provenance_audit.md)

**Loại:** SỬA THEO AUDIT — không thêm sao, không mở Đại vận / Lưu niên, không thêm doctrine mới,
không thêm luật tương tác. **Coverage giữ nguyên 90/90.**

Mọi con số dưới đây đo trực tiếp từ code. Chạy lại:

```powershell
cd webapp
python tools\fate_reader_aux_star_provenance_audit.py
python tools\check_fate_reader_aux_stars.py
```

---

## 0. Một câu trước khi vào bảng

Audit #245 không tìm thấy một registry nói quá. Nó tìm thấy một **lớp chiếu** nói quá, và một
**ràng buộc cấu trúc** sinh ra mười một câu không có căn cứ. v1.1 sửa đúng hai chỗ đó và không đi
xa hơn.

Ba con số của audit, và điều đã thay đổi:

| Audit #245 đo được | v1.1 |
| ------------------ | ---- |
| **69/69 sao có `favourable` / `difficult` giống hệt nhau ở cả năm trục** — hai phần ba mỗi lượt đọc chưa từng được chiếu | `AxisReading` cho phép override **cả ba trường**. **26/36** override nay viết riêng hai vế cho trục; 10 override còn lại **giữ lại** hai vế và nói rõ là chưa đọc lại, thay vì cho bản chung đi thẳng vào miền |
| **45/45 core chiếu vào trục sức khoẻ bằng thay danh từ, `dp.leaks()` bắt 0** — guard là từ điển 30 cụm, không phải guard ngữ nghĩa | **`native_axes`** — semantic permission, kiểm **trước** phép thay danh từ. 14 sao khai, **17 lượt đọc bị giữ lại** vì không có quyền chiếu |
| **11 mệnh đề cấp câu là product interpretation chưa đủ căn cứ**, 6 trong số đó nằm ở `favourable` của sát tinh | 6 **rút**, 4 **viết lại**, 1 **giữ lại**. Ràng buộc "phải đủ hai mặt" hạ xuống thành mặc định thoát được **bằng cách viết lý do** |

Và một điều audit chỉ nêu chứ chưa sửa được: **`doctrine` từng là hằng số đội lốt dữ liệu**
(69/69 = `DOCTRINE_COMMON`). Nay là `62 / 3 / 4`, và có thêm trường `fidelity` mang đúng bốn nhãn
của audit.

---

## 1. Cơ chế đã đổi — bốn thứ, không hơn

### 1.1 `AxisReading` — một trục ghi đè cả ba trường

```python
_HEALTH: AxisReading(
    "Nền sức khỏe có nhịp gắt: dùng sức theo lối dứt điểm, nên chỗ hao thường tới nhanh…",
    difficult="dễ đẩy quá mức trong một đợt, và phần hồi lại bị bỏ qua")
```

Một override **chỉ viết core** thì hai vế biểu hiện **bị giữ lại**, không kế thừa. Lý do là câu
của chính audit: nếu nghĩa nền sai đủ để phải viết lại ở trục này, thì hai vế bản chung không
đương nhiên đúng ở đây. Chỗ giữ lại được nêu thành một dòng (`EXPRESSION_NOTE_NOT_REREAD`), nên
người đọc thấy một quyết định chứ không thấy một khoảng trống.

### 1.2 `native_axes` — semantic permission cho phép chiếu

> **Một mệnh đề không trở thành nghĩa ở miền khác chỉ vì bị thay danh từ.**

`native_axes` khai những trục mà mệnh đề nền **thực sự nói về**. Ở trục khác, sao chỉ tới được
bằng một `by_axis` **viết tay**; không có thì im lặng, với lý do `NO_SEMANTIC_PERMISSION`.

Quan trọng là **thứ tự kiểm**: quyền chiếu được hỏi *trước* phép thay danh từ, còn `dp.leaks()`
chạy *sau*. Đó là lý do guard cũ bắt 0/45 — nó soi chữ trong một câu đã được dựng xong, nên một
mệnh đề thuộc trọn về miền khác vẫn lọt miễn là nó tránh đúng 30 cụm danh từ. Một quyền không
tránh được bằng cách đổi chữ.

14 sao khai quyền chiếu. 11 trong số đó là danh sách §P5 của audit — những sao mà nghĩa nền nói về
**giấy tờ, danh phận, thứ bậc, hoặc lời người khác nói về mình**:

Quan Phù · Quan Phủ · Phi Liêm · Trực Phù · Thai Phụ · Phong Cáo · Quốc Ấn · Tam Thai · Bát Tọa ·
Thiên Quan · Thiên Trù

Ba sao còn lại là Đào Hoa, Hồng Loan, Quả Tú — nghĩa nền thuộc về quan hệ và sắc thái, và thay
danh từ vào trục tài chính cho ra *"Tài chính có nét lặng: giữ trong lòng nhiều hơn là chia ra"*.

### 1.3 Ràng buộc hai mặt — mặc định, thoát được bằng cách viết ra

`__post_init__` cũ từ chối một sao `INTERPRETABLE` khai thiếu một mặt. Ý định đúng — *một cát tinh
không có giá và một sát tinh không có ích là hai nửa của cùng một lỗi* — nhưng với sát tinh, nguồn
thường **chỉ có một mặt**, nên ràng buộc đó đang **tạo áp lực cấu trúc buộc phải viết ra một vế
nguồn không cấp**. Sáu trong mười một mệnh đề của §8.2 sinh ra từ đúng chỗ này.

Nay: thiếu một mặt thì phải điền `one_sided_reason`. Đủ hai mặt mà vẫn điền lý do cũng bị từ chối.
**Im lặng phải viết ra lý do là một thứ khác hẳn im lặng rơi vào.**

Sáu sao hiện nêu một mặt: **Địa Không, Địa Kiếp, Kình Dương, Đà La, Kiếp Sát, Thiên Hư** — cả sáu
đều là sát tinh, đúng như audit dự đoán.

### 1.4 `fidelity` — và `doctrine` thôi làm hằng số

`doctrine` trả lời *"trường nghĩa của sao này đã ngã ngũ trong nguồn chưa"*. `fidelity` trả lời
*"câu đang in đứng cách trường nghĩa đó bao xa"*. Hai câu hỏi khác nhau, và audit chứng minh bằng
cách chỉ ra hai sao mang `note` tự khai là product interpretation trong khi `doctrine` ghi
`DOCTRINE_COMMON` — chỉ một trong hai được máy đọc, và đó là cái sai.

| | v1.0 | v1.1 |
| - | ---- | ---- |
| `doctrine` của 69 sao đang phát ngôn | `COMMON` 69 | `COMMON` 62 · `CONTESTED` 3 · `NONE` 4 |
| `fidelity` | *(không có trường)* | `SS` 27 · `PA` 34 · `PI` 7 · `SP` 1 |

Ràng buộc duy nhất giữa hai trường, và là ràng buộc phải đúng: **không được khai
`SOURCE_SUPPORTED_SEMANTIC` khi `doctrine` chưa `COMMON`** — không thể *phát biểu lại* một trường
nghĩa mà nguồn chưa ngã ngũ. Và một sao đang công bố nghĩa trên nền chưa ngã ngũ (`SOURCE_PENDING`)
không được khai `COMMON`.

Sao đã hạ mức: **Ân Quang, Thiên Quý** → `DOCTRINE_NONE` (đúng với `note` của chính chúng);
**Thiếu Dương, Thiếu Âm** → `DOCTRINE_NONE`; **Tử Phù, Trực Phù, Thiên Không** → `DOCTRINE_CONTESTED`.

### 1.5 Miếu / hãm — **không** thêm, và nói rõ vì sao

`BRIGHTNESS_DATA_UNAVAILABLE` khai thành dữ liệu: bảng độ sáng của engine
(`tuvi.BRIGHTNESS_TABLE_ID`) chỉ có **14 chính tinh**, nên không có giá trị chuẩn để điều kiện hóa
phụ tinh. Bốn sao mà nguồn đọc theo miếu/hãm — **Kình Dương, Đà La, Hỏa Tinh, Linh Tinh** — nay
mang thêm một `boundary` nói đúng điều đó, và `selftest` fail nếu thiếu. Một hạn chế chỉ nằm trong
docstring là một hạn chế người đọc không bao giờ biết.

### 1.6 Role giữ toàn cục — §9 trả lời bằng `by_axis`

Bốn `ROLES` giữ nguyên và giữ toàn cục. Năm chỗ nguồn thực sự đổi cách đọc theo cung được diễn đạt
bằng **nghĩa theo trục**, cơ chế vốn đã có sẵn cho đúng việc này:

| Sao | Nguồn đọc khác ở đâu | v1.1 |
| --- | -------------------- | ---- |
| Thiên Hình | Ở Quan Lộc là **lợi** cho nghề luật – y – quân | `by_axis[CAREER]` đủ ba trường; role vẫn `PRESSURE` |
| Lộc Tồn | Ở Mệnh nguồn kèm luôn vế cô độc, bảo thủ | `by_axis[SELF]` đủ ba trường; role vẫn `SUPPORT` |
| Đào Hoa | Ở Phu Thê nghiêng áp lực, ở Quan Lộc nghiêng trợ lực | `by_axis[FAMILY]` và `by_axis[CAREER]` đủ ba trường |
| Thiên Mã | Ở Thiên Di thuận, ở Điền Trạch bất an | `by_axis[CAREER]` / `by_axis[WEALTH]` |
| Cô Thần / Quả Tú | Ở Phúc Đức gần trung tính hơn | **chưa diễn đạt được** — xem §5 |

Đổi role theo miền sẽ phải đụng vào `ROLE_READING_ORDER` và vào khẳng định *không vai phụ tinh nào
là vai lõi*, để đổi lấy đúng một sắc thái mà `by_axis` đã nói được. Audit đo được role đoán được từ
cột cát/hung ở **59/69** sao; cho nó năm biến thể theo trục là làm phức tạp một thứ chưa dùng hết.

### 1.7 Giới tính — điều kiện duy nhất bị bỏ mà không có lý do kỹ thuật

Nguồn Việt ngữ luận **Cô Thần chủ yếu cho nam mệnh, Quả Tú cho nữ mệnh**. Khác miếu/hãm, dữ liệu ở
đây engine **đã có** — giới tính là input của mọi lá số.

`AuxStar.gender` mang điều kiện; `for_palace(name, palace, gender)` áp dụng nó. **Giới tính không
biết thì không áp dụng**: một caller không cầm lá số (tool audit, selftest) vẫn thấy đủ sao, vì im
lặng mua bằng một input vắng mặt là loại im lặng tệ nhất. `palace_mechanism` đọc giới tính từ chính
lá số và báo cáo riêng qua `auxNotForGender` — *"nguồn luận các sao sau cho mệnh khác giới với lá số
này"* — chứ không gộp vào *"chưa có cách đọc được cấp phép cho miền này"*, vì đó là hai câu khác
nhau và chỉ một câu đúng.

---

## 2. BEFORE / AFTER — tám vết ngữ nghĩa

Ký hiệu: **BEFORE** = registry v1.0 · **AFTER** = registry v1.1. Câu ở cả hai nhịp lấy từ code đang
chạy, không viết lại.

### TRACE-1 — Địa Không: mặt thuận không có trong nguồn

```
NGUỒN         Địa Không: hư không, mưu sự bất thành — tính toán không thành hiện thực.
              Nguồn KHÔNG cấp cho Địa Không một mặt thuận ở mức toàn cục.

BEFORE core   "lĩnh vực này có chỗ trống: điều tưởng nắm chắc lại tuột…"          → trung thực ✔
BEFORE fav    "nhìn thoáng, ít bám chấp, dám nghĩ khác và dám bỏ cái đã cũ"       → VƯỢT NGUỒN ✘
              (đọc chữ 空 theo nghĩa buông chấp của nhà Phật, in ở CẢ NĂM trục)

AFTER  core   "lĩnh vực này có chỗ trống: điều tưởng nắm chắc lại tuột…"          → giữ nguyên
AFTER  fav    — RÚT —
AFTER  why    "Vế thuận cũ đọc chữ 空 theo nghĩa buông chấp của nhà Phật. Trong Tử Vi, Địa Không
               là hư không và mưu sự bất thành, và nguồn không cấp cho sao này một mặt thuận ở
               mức toàn cục."
AFTER  dif@   Tật Ách  : "dễ tính sai phần còn lại, nên nghỉ muộn hơn lúc đáng nghỉ"
              Tài Bạch : "dễ dựng kế hoạch trên phần chưa cầm, nên hụt ở đúng chỗ đã tin"
              Phu Thê  : "dễ tin là đã nói rõ trong khi phần quan trọng chưa từng được nói"
                                                          → mặt khó nay ĐƯỢC CHIẾU theo trục ✔
```

Hai việc cùng lúc, và chúng là hai phát hiện khác nhau của audit: vế thuận không có căn cứ bị rút,
còn vế khó — vốn có căn cứ nhưng chưa từng được chiếu — nay viết riêng cho từng trục.

### TRACE-2 — Phục Binh: đổi chủ ngữ, và một mệnh đề về kế toán

```
NGUỒN         Phục Binh: quân mai phục — MỘT NGƯỜI ngầm hãm hại, tiểu nhân ám toán.
              Chủ thể của mệnh đề là NGƯỜI.

BEFORE core   "lĩnh vực này có phần ngầm: ĐIỀU đáng chú ý không nằm ở chỗ nhìn thấy"
              Chủ thể là THÔNG TIN.                                     → ĐỔI CHỦ THỂ ✘
BEFORE @TB    "Tài chính có phần chưa lộ: KHOẢN đáng chú ý thường là khoản không nằm trong
               bảng đang nhìn"                                          → MỆNH ĐỀ VỀ KẾ TOÁN ✘

AFTER  core   không đổi — việc đưa chủ thể về lại "một người ngầm hãm hại" là NÂNG mức khẳng
              định cho một sát tinh, và boundary "không suy ra việc bị phản bội" tồn tại đúng
              để chặn điều đó. Nhãn fidelity giữ PRODUCT_ABSTRACTION và ghi rõ khoảng cách.
AFTER  @TB    — IM LẶNG (AXIS_DECLINED) —
```

Đây là chỗ duy nhất trong mười một mệnh đề mà câu trả lời là **không nói gì**. Override cũ đi xa
hơn cả nghĩa nền vốn đã dịch chuyển, nên viết lại nó sẽ là viết một mệnh đề mới trên một mệnh đề
mới. Trục tài chính im lặng và nói ra rằng nó im lặng.

### TRACE-3 — Kình Dương: một mệnh đề có điều kiện đang phát ngôn vô điều kiện

```
NGUỒN         Kình Dương (dương nhận): hình thương, cương liệt, tranh chấp, thương tật.
              Nguồn CÓ nét quyết đoán — nhưng đọc theo MIẾU/HÃM: ở miếu nhấn mặt thuận,
              ở hãm gần như chỉ còn mặt hại.

BEFORE fav    "quyết đoán, dám cắt phần thừa và dám chịu phần khó"      → CÓ trong nguồn,
                                                                          MẤT điều kiện ✘
AFTER  fav    — RÚT —
AFTER  why    "Nguồn có cấp cho Kình Dương nét quyết đoán, nhưng cấp theo điều kiện miếu/hãm.
               Bảng độ sáng của engine chỉ có cho chính tinh, nên vế thuận ở đây sẽ là một
               mệnh đề có điều kiện đang được phát ngôn vô điều kiện."
AFTER  bound  + "Nguồn đọc sao này nặng nhẹ khác nhau theo miếu hãm; bảng độ sáng hiện chỉ có
                 cho chính tinh, nên câu ở đây nói ở mức chung cho mọi vị trí."
                 (cùng boundary cho Đà La, Hỏa Tinh, Linh Tinh)
AFTER  dif@   Tật Ách  : "dễ đẩy quá mức trong một đợt, và phần hồi lại bị bỏ qua"
              Tài Bạch : "dễ quyết trước khi đủ dữ kiện, và phần sửa lại thường tốn hơn phần
                          ban đầu"
              Phu Thê  : "dễ để lại vết ở chỗ vừa nói rõ, và phần hàn lại cần lâu hơn phần nói"
```

**Không thêm miếu/hãm.** Engine không có dữ liệu, và bịa một bảng độ sáng cho phụ tinh là một
phỏng đoán mặc áo doctrine — tệ hơn khoảng trống. Điều làm được là **nói ra khoảng trống**, ở chỗ
người đọc câu cũng đọc thấy.

### TRACE-4 — Thiên Mã: hai câu cãi nhau, sửa bằng một chữ

```
NGUỒN         Thiên Mã (dịch mã): di chuyển, bôn ba, xuất ngoại, đổi chỗ ở.

BEFORE core   "lĩnh vực này ưa động: ĐỔI CHỖ, đổi việc hoặc đổi nhịp thì thông hơn ngồi yên"
BEFORE bound  "không suy ra việc xuất ngoại hay CHUYỂN CHỖ Ở"           → hai câu cãi nhau ✘

AFTER  core   "lĩnh vực này ưa động: ĐỔI MÔI TRƯỜNG, đổi việc hoặc đổi nhịp thì thông hơn…"
AFTER  bound  không đổi                                                  → hết mâu thuẫn ✔
AFTER  @TB    "…nguồn vào gắn với việc đi lại và đổi MÔI TRƯỜNG hơn là với việc ngồi một chỗ"
AFTER  f/d@   Tật Ách  : f "hồi lại nhanh khi được đổi nhịp thay vì được nghỉ hẳn"
                         d "dễ đổi nhịp liên tục tới mức không đoạn nào đủ dài để thành nền"
              Tài Bạch : f "xoay được nhanh khi một hướng tắc"
                         d "dễ đứt mạch vì đổi hướng trước khi hướng cũ kịp trả phần"
              Phu Thê  : f "ít bám chặt, nên người kia còn khoảng thở"
                         d "dễ để khoảng cách thành nếp, và phần quay lại thì chậm"
```

Bỏ vế cụ thể nhất của nguồn (xuất ngoại) là quyết định đúng và **được giữ**. Đây là lỗi diễn đạt
thuần tuý, và nó không đụng vào nghĩa — đúng như audit nói.

### TRACE-5 — Đào Hoa: một mệnh đề về cơ chế tuyển dụng

```
NGUỒN         Đào Hoa: sức hút, duyên; trong nguồn gắn với chuyện nam nữ.

BEFORE @QL    "Công việc có phần được để ý: quan hệ mở nhanh và CỬA VÀO THƯỜNG TỚI QUA NGƯỜI
               CHỨ KHÔNG QUA HỒ SƠ"                          → mệnh đề về cơ chế tuyển dụng ✘
BEFORE @TB    "Tài chính có sức hút: dễ được để ý và dễ mở đường bằng thiện cảm"
               + "tạo thiện cảm nhanh, MỞ QUAN HỆ DỄ và ĐƯỢC NHỚ MẶT"   → thay danh từ, hết ✘

AFTER  @QL    "Công việc có phần được để ý: thiện cảm mở đường nhanh, nên phần giữ nhịp mới là
               phần phải cố ý."
               f "được nhớ mặt, và phần hợp tác thường mở ra dễ"
               d "dễ được để ý hơn phần việc đã làm, nên phần thực làm dễ bị nói tới sau"
AFTER  @TB    — IM LẶNG (NO_SEMANTIC_PERMISSION) —
AFTER  @TA    — IM LẶNG (NO_SEMANTIC_PERMISSION) —
              native_axes = (SELF, CAREER, FAMILY)
```

Trục Quan Lộc giữ lại đúng phạm vi *sức hút* mà nguồn cấp và bỏ phần suy ra **cách người ta được
nhận việc**. Trục tài chính im lặng vì "sức hút" không có cách đọc riêng ở đó — trước đây nó có,
và nó là một danh từ bị thay chứ không phải một nghĩa.

### TRACE-6 — Thiên Hình: nguồn đổi vai theo cung, role vẫn toàn cục

```
NGUỒN         Thiên Hình: hình pháp, kỷ luật, ranh giới cứng; HỢP NGHỀ LUẬT – Y – QUÂN.
              Vế "hợp nghề" là một mệnh đề THEO CUNG (Quan Lộc), không phải toàn cục.

BEFORE role   PRESSURE (toàn cục)
BEFORE @QL    "Công việc có kỷ luật cứng và ranh giới rõ, kèm chỗ dễ căng vì ranh giới đó"
               + hai vế bản chung                            → vế "hợp nghề" không nói được ✘

AFTER  role   PRESSURE — KHÔNG ĐỔI
AFTER  @QL    "Công việc có kỷ luật cứng và ranh giới rõ, HỢP VỚI PHẦN VIỆC PHẢI THEO CHUẨN VÀ
               PHẢI PHÂN ĐỊNH ĐÚNG SAI"
               f "giữ được chuẩn khi việc đòi chuẩn, và không ngại phần phải nói rõ đúng sai"
               d "dễ siết chặt phần quy trình, nên chỗ va trong việc thường là chỗ nguyên tắc
                  chứ không phải chỗ năng lực"
```

Đây là câu trả lời cho §9 ở dạng chạy được: **nội dung đổi theo trục, vai không đổi.** Người đọc
nhận đúng sắc thái nguồn cấp, và `ROLE_READING_ORDER` cùng khẳng định *không vai phụ tinh nào là
vai lõi* không phải nhúc nhích.

### TRACE-7 — Cô Thần: điều kiện giới tính, cuối cùng cũng được áp

```
NGUỒN         Cô Thần: cô đơn, hình khắc lục thân — CHỦ YẾU LUẬN CHO NAM MỆNH.

BEFORE        PRESSURE toàn cục, không điều kiện giới tính nào.
              Một lá số nữ vẫn đọc đủ Cô Thần ở cả năm trục.            → MẤT ĐIỀU KIỆN ✘

AFTER         gender = "nam"
              lá số NAM      → đọc bình thường ở cả năm trục
              lá số NỮ       → IM LẶNG (GENDER), và cung báo cáo lý do:
                               "Nguồn luận các sao sau cho mệnh khác giới với lá số này…"
              chưa biết giới → đọc bình thường (không im lặng vì một input vắng mặt)
```

### TRACE-8 — Quả Tú: giới tính, và một câu không nói gì về tài chính

```
NGUỒN         Quả Tú: cô quả — CHỦ YẾU LUẬN CHO NỮ MỆNH.

BEFORE        PRESSURE toàn cục.
BEFORE @TB    "Tài chính có nét lặng: GIỮ TRONG LÒNG nhiều hơn là chia ra"
                                             → đúng ngữ pháp, rỗng nghĩa về tài chính ✘

AFTER         gender = "nữ"
              native_axes = (SELF, CAREER, FAMILY)
              lá số NỮ, Tài Bạch  → IM LẶNG (NO_SEMANTIC_PERMISSION)
              lá số NAM           → IM LẶNG (GENDER) ở mọi cung
              Tật Ách             → vẫn đọc, vì có nghĩa viết riêng cho trục
```

Hai cơ chế độc lập chồng lên nhau ở đúng sao này, và thứ tự kiểm là có chủ ý: **giới tính hỏi
trước**, vì nó là điều kiện của doctrine về *sao*, còn quyền chiếu là điều kiện về *miền*.

---

## 3. Đo lại sau khi sửa

```
sao đang phát ngôn                                     : 69      (không đổi — coverage 90/90)
sao khai semantic permission                           : 14
lượt đọc bị giữ lại vì không có quyền chiếu            : 17
override viết riêng cả hai vế biểu hiện                : 26 / 36
sao nêu một mặt biểu hiện, kèm lý do đã viết           :  6      (đều là sát tinh)
sao mang điều kiện giới tính của doctrine              :  2
doctrine levels của tập đang phát ngôn                 : COMMON 62 · CONTESTED 3 · NONE 4
fidelity levels                                        : SS 27 · PA 34 · PI 7 · SP 1
lỗi selftest của registry                              :  0
lỗi selftest của palace_mechanism                      :  0
câu mang tương tác nhân quả (strict)                   :  0 / 2369
```

Hai con số cố tình **không** đổi, và đó là kết quả chứ không phải thiếu sót:

- **P3 — hợp đồng chiều vẫn no-op ở 4/5 trục.** Không đụng tới, vì sửa nó là mở rộng
  `excluded_dimensions` cho bốn trục còn lại, tức là **thêm doctrine mới**. Đề bài cấm.
- **P4 — Địa Không / Thiên Không / Tử Phù vẫn trùng ô `ATTACHMENT+CHANGE / PRESSURE`.** Phân biệt
  lại ba sao này là khuyến nghị #6 của audit và **không** nằm trong đề bài. Nó cũng đòi một quyết
  định doctrine thật, không phải một chỉnh sửa cơ chế.

---

## 4. Cái gì canh cho những sửa đổi này không quay lui

Một phát hiện chỉ nằm trong tài liệu là một phát hiện không có gì đứng sau. Ba lớp:

| Lớp | Ở đâu | Bắt được gì |
| --- | ----- | ----------- |
| `aux_stars.RETIRED_CLAUSES` | registry | Mười một mảnh câu đã rút, so khớp không phân biệt hoa thường trên **mọi** chuỗi của entry. Viết lại một trong số đó — kể cả trong một comment giải thích — thì `selftest` fail. Đã bắt đúng một lần ngay trong đợt này: phần giải thích trích lại nguyên văn câu vừa rút. |
| `aux_stars.selftest()` | registry | Quyền chiếu được kiểm **như kết quả** chứ không như ý định; mọi trường của `AxisReading` bị soi rò từ vựng; thiếu mặt biểu hiện mà không có lý do là fail; `doctrine` quay lại thành hằng số là fail; điều kiện giới tính **đọc ra như nhau cho cả hai** là fail. |
| `fate_reader_aux_star_provenance_audit.check_v11_remedies()` | tool audit | Bảy phát hiện của audit nay được **khẳng định** chứ không chỉ in ra. Thêm `check_judgement_matches_registry()`: nhãn của audit và trường `fidelity` của registry phải là cùng một chuỗi — hai bản sao của một sự thật mà không bao giờ so nhau thì là một sự thật và một lời nói dối đang chờ. |

Và `AUDITED_DIGESTS` đã làm đúng việc nó sinh ra để làm: mọi vân tay đều đổi, và mỗi sao đổi đều
**được đọc lại** trước khi dán vân tay mới — chứ không phải ngược lại.

Một lần fail đáng kể trong đợt này: `check_v11_remedies` bắt được override trục Quan Lộc của Thiên
Hình in ra một vế khó **trùng từng chữ** với bản chung. Câu đó do người viết trùng chứ không phải
do đi thẳng qua — nhưng một chuỗi giống hệt thì không phân biệt được với một chuỗi kế thừa, và một
kiểm tra không phân biệt được thì không phải là một kiểm tra. Đã viết lại.

---

## 5. Còn lại gì

- **Cô Thần / Quả Tú ở Phúc Đức.** §9 nói nguồn đọc gần trung tính hơn ở cung này. `AXIS_FOR_PALACE`
  xếp **cả Mệnh lẫn Phúc Đức** vào trục `SELF`, nên `by_axis` không tách được hai cung. Không giả vờ
  sửa: cần điều kiện **theo cung**, không phải theo trục, và đó là một thay đổi cơ chế khác.
- **Miếu / hãm.** Đã khai thành hạn chế dữ liệu, không lấp. Muốn lấp thì phải có bảng độ sáng cho
  phụ tinh trong `tuvi.py`, và đó là dữ liệu doctrine chứ không phải code.
- **P3, P4.** Xem §3.
- **10/36 override vẫn chưa có hai vế viết riêng.** Chúng **giữ lại** hai vế và nói ra điều đó, nên
  trạng thái là đúng chứ không sai — nhưng nội dung mỏng hơn mức có thể. Viết tiếp là việc an toàn
  và làm dần được.

**Dừng để review.** Không có thay đổi nào ngoài phạm vi audit #245 nêu tên.
