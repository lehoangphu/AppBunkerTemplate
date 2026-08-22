# Phụ tinh — kiểm toán độ sáng (positional strength)

> **Phạm vi.** Toàn bộ **90 phụ tinh** engine an trên mọi lá số. Trả lời bốn câu hỏi: sao nào thực
> sự có doctrine về độ sáng, sao nào có bảng đủ ổn định để sản phẩm nhận, sao nào contested, và sao
> nào không áp dụng khái niệm này.
>
> **Kết quả (v1.1):** nhận **10**, giữ lại vì bất đồng **0**, không áp dụng **80**.
>
> **Không có architecture mới.** Không thêm scope, authority, rule family hay framework. Bảng nằm
> cạnh bảng độ sáng chính tinh trong `tuvi.py`; phần điều kiện hoá nằm cạnh nghĩa nó điều kiện trong
> `aux_stars.py`; phân loại nằm ở `aux_star_positional.py` và không sở hữu gì khác ngoài phân loại.

---

## 0. Vì sao việc này là *gỡ over-claim*, không phải *thêm nội dung*

Đây là chỗ trực giác sai, và cả hai bản audit trước đều đã ghi nó:

* `docs/aux_star_semantic_provenance_audit.md` §5.1 — doctrine đọc **Kình Dương, Đà La, Hỏa Tinh,
  Linh Tinh** rất khác nhau theo vị trí; engine không có ô nào để điều kiện hoá.
* `docs/publication_policy_audit.md` §6 — khoảng trống đó **không phải** do source policy chặn.
  Không `SOURCE_PENDING` nào từ chối, không guard nào từ chối. `tuvi._BRIGHTNESS` chỉ đơn giản là
  có 14 chính tinh và không có gì khác.

Hệ quả:

> Vế `favourable` của bốn sát tinh đang được in **vô điều kiện** cho một mệnh đề mà nguồn chỉ cấp
> **có điều kiện**.

Cụ thể, trước thay đổi này, một lá số có **Kình Dương tại Dậu (hãm)** vẫn được in nguyên câu
*"quyết đoán, dám cắt phần thừa và dám chịu phần khó"* — tức là bản đọc của **miếu địa**. Không có
chỗ nào trong đường ống biết hai trường hợp ấy khác nhau. Điều kiện hoá làm bản luận **dè dặt hơn**,
không phải rộng hơn.

---

## 1. Bảng được chọn

`FR_AUX_POSITIONAL_STRENGTH_v1.0` — bảng **do sản phẩm chọn**, `reviewStatus = SOURCE_PENDING`,
**không bao giờ `LOCKED`**. Nó cố ý **tách khỏi** `VI_THAI_THU_LANG_v1.0`: trộn một bảng
SOURCE_PENDING vào một bảng đã ghim tác giả và tác phẩm sẽ hạ provenance của cả 168 ô chính tinh để
đổi lấy bốn sát tinh có độ sáng.

| Sao | Ô | Tý | Sửu | Dần | Mão | Thìn | Tỵ | Ngọ | Mùi | Thân | Dậu | Tuất | Hợi |
| --- | -: | -- | --- | --- | --- | ---- | -- | --- | --- | ---- | --- | ---- | --- |
| **Kình Dương** | 8/8 | Hãm | **Miếu** | — | Hãm | **Miếu** | — | Hãm | **Miếu** | — | Hãm | **Miếu** | — |
| **Đà La** | 8/8 | — | **Miếu** | Hãm | — | **Miếu** | Hãm | — | **Miếu** | Hãm | — | **Miếu** | Hãm |
| **Hỏa Tinh** | 12/12 | Hãm | Bình | **Miếu** | Đắc | Hãm | Bình | **Miếu** | Đắc | Hãm | Bình | **Miếu** | Đắc |
| **Linh Tinh** | 12/12 | Hãm | Bình | **Miếu** | Đắc | Hãm | Bình | **Miếu** | Đắc | Hãm | Bình | **Miếu** | Đắc |

Dấu `—` là địa chi sao đó **không bao giờ an tới**, không phải ô bỏ trống.

### 1.1 Căn cứ

* **Kình Dương** an ở `Lộc Tồn + 1`, **Đà La** ở `Lộc Tồn − 1`, và Lộc Tồn không bao giờ ở tứ mộ.
  Nên Kình Dương chỉ tới `{Tý Sửu Mão Thìn Ngọ Mùi Dậu Tuất}` và Đà La chỉ tới
  `{Sửu Dần Thìn Tỵ Mùi Thân Tuất Hợi}`. Cách đọc cổ điển — **sáng ở tứ mộ, hãm ở tứ chính (Kình) /
  tứ sinh (Đà)** — chia **đúng trọn** hai tập đó. Không ô nào thừa, không ô nào phải suy ra. Đây là
  lý do hai sao này là ca nhận mạnh nhất trong cả lục sát.
* **Hỏa Tinh / Linh Tinh** tới đủ 12 địa chi và được chấm theo **tam hợp cục** của địa chi đối với
  hành hỏa của chính chúng: hỏa cục (Dần Ngọ Tuất) **miếu**; mộc cục (Hợi Mão Mùi) **đắc** vì mộc
  sinh hỏa; kim cục (Tỵ Dậu Sửu) **bình**; thủy cục (Thân Tý Thìn) **hãm** vì thủy khắc hỏa. Hai
  đầu — hỏa cục miếu và thủy cục hãm — là chỗ mọi nguồn nói giống nhau.

### 1.2 Cột đối chiếu (công bố, không dùng)

Đúng tiền lệ `_BRIGHTNESS_ALT_CELLS`: `FR_AUX_POSITIONAL_STRENGTH_ALT_v1.0` ghi những ô mà một cách
đọc phổ biến khác chấm khác. Engine **không bao giờ đọc grade từ cột này**; nó chỉ để lá số *nói
được* chỗ bất đồng.

| Ô | Bảng đang dùng | Cách đọc khác |
| - | -------------- | ------------- |
| Kình Dương, Đà La ở tứ mộ | Miếu | **Đắc** |
| Hỏa Tinh, Linh Tinh ở Tỵ Dậu Sửu | Bình | **Vượng** |
| Hỏa Tinh, Linh Tinh ở Hợi Mão Mùi | Đắc | **Vượng** |

Trên 8 lá số kiểm thử, cột này công bố **15 ô**.

---

## 2. Tám sao từng **contested** — và cách chúng được giải quyết ở v1.1

### 2.0 Vấn đề nằm ở phương pháp, không nằm ở nguồn

v1.0 giữ lại tám sao vì "các nguồn bất đồng". Đọc lại thì **mọi bất đồng ghi ở bảng dưới đều là bất
đồng *giữa các trường phái***: chúng được tìm ra bằng cách đặt bảng của nhiều dòng cạnh nhau rồi
thấy chúng không khớp. Việc đó sẽ không bao giờ khớp, và đọc thêm bao nhiêu nguồn cũng không làm nó
khớp. So từng ô giữa các trường phái không cho ra một câu trả lời — nó chỉ cho ra một **phiếu bầu**,
và một phiếu bầu cho ra một bảng **không ai từng viết**.

Nên v1.1 hỏi một câu khác: **một truyền thống được nêu tên nói gì?**

### 2.1 Truyền thống được chọn, và vì sao là truyền thống đó

**`VI_THAI_THU_LANG_AUX_v1.0` — Vân Đằng Thái Thứ Lang, *Tử Vi Đẩu Số Tân Biên*, mục §3 "Đặc tính
các sao".**

Đây **chính là tác phẩm engine đang dùng cho độ sáng 14 chính tinh** (`VI_THAI_THU_LANG_v1.0`). Nên
lựa chọn này không mở thêm một trường phái nào vào sản phẩm; nó **đóng bớt một chỗ lệch**: từ nay độ
sáng của chính tinh và của phụ tinh cùng ra từ một tác phẩm, thay vì một bên có nguồn và một bên do
sản phẩm ghép.

* `reviewStatus = PARTIALLY_VERIFIED` — đã khóa **tác giả, tác phẩm và số mục** (§3.17, §3.19,
  §3.21, §3.31, §3.32), các mục được đọc nguyên văn. **Chưa** đối chiếu tới một ấn bản in và số
  trang. Không phải `LOCKED`, và nói thẳng như vậy.
* **TTL chấm phụ tinh theo *hai* bậc, không phải năm.** Mọi mục ở §3 đều viết "Đắc địa: `<các
  cung>`" rồi "Hãm địa: `<khi ấy ra sao>`". Ông nêu đích danh các cung đắc và để hãm là phần còn
  lại. Bảng hai bậc vì thế là **hình dạng của chính nguồn**; dựng thêm ô Miếu/Vượng/Bình cho những
  sao ấy là thêm một độ chính xác ông không viết. Đắc → băng `STRONG`, Hãm → băng `WEAK`, đúng cặp
  băng mà `aux_stars.by_state` đã điều kiện hoá sẵn.

### 2.2 Ba "bất đồng trường phái" tan ngay khi đọc một nguồn

| Bất đồng ghi ở v1.0 | Điều tác phẩm được chọn thực sự viết |
| ------------------- | ------------------------------------ |
| Không/Kiếp: "Tỵ Hợi" hay "Dần Thân Tỵ Hợi"? chấm chung bảng hay ngược nhau? | §3.21 viết **hai sao trong một mục, một danh sách**: đắc địa ở **Dần, Thân, Tỵ, Hợi**. Chung bảng, và đủ bốn tứ sinh. |
| Xương/Khúc: chung bảng hay mỗi sao một bảng theo ngũ hành? | §3.17 viết **hai sao trong một mục, một danh sách**: đắc địa ở **Thìn, Tuất, Sửu, Mùi, Tỵ, Hợi**. Có ghi ngũ hành của từng sao, nhưng **không** vì thế mà tách bảng. |
| Hình/Diêu: "Dần Mão Dậu Tuất" hay "Dần Mão Thân Dậu"? | **Không phải một sao bị hai trường phái tranh nhau — là bảng của hai sao khác nhau bị lẫn làm một.** §3.31 Thiên Hình đắc ở **Dần, Thân, Mão, Dậu**; §3.32 Thiên Riêu đắc ở **Dần, Mão, Dậu, Tuất**. |

Mục cuối là lý lẽ mạnh nhất cho phương pháp: một phiếu bầu từng ô giữa hai danh sách ấy sẽ ghép ra
một bảng lai cho một sao **và để sao kia sai hoàn toàn**.

### 2.3 Hai sao chuyển thành **không áp dụng**, và đó là một câu trả lời

§3.19 xếp **Tả Phụ – Hữu Bật** là *trợ tinh, phù tinh* và chấm chúng hoàn toàn theo sao đi kèm —
"gặp nhiều sao tốt đẹp: làm cho tốt đẹp thêm; gặp nhiều sao xấu xa: làm cho xấu xa thêm" — **không
nêu một địa chi nào**.

Đây không phải khoảng trống. Trong truyền thống này, sức của Tả Hữu **là** sức của cấu trúc chúng
phò, nên chấm miếu/hãm riêng cho chúng là mâu thuẫn với chính cách đọc ấy. Bảng "Tả Hữu sáng ở tứ
mộ" có thật trong bình chú Việt ngữ **đời sau** (miếu Thìn Tuất, vượng Sửu Mùi), nhưng lấy nó vào
đây là trộn hai nguồn để lấp một ô mà nguồn đã chọn **cố ý để trống**. Hai sao vì thế mang
`NOT_APPLICABLE / GRADED_OTHERWISE`, và bảng đời sau được ghi lại ở đây để audit chứ không vào
runtime.

### 2.4 Bảng cuối của tám sao

| Sao | Trạng thái v1.1 | Bảng (đắc địa) | Nguồn |
| --- | --------------- | -------------- | ----- |
| **Địa Không** | `ADOPTED` | Dần, Thân, Tỵ, Hợi — còn lại hãm | §3.21 |
| **Địa Kiếp** | `ADOPTED` | Dần, Thân, Tỵ, Hợi — chung mục với Địa Không | §3.21 |
| **Văn Xương** | `ADOPTED` | Thìn, Tuất, Sửu, Mùi, Tỵ, Hợi — còn lại hãm | §3.17 |
| **Văn Khúc** | `ADOPTED` | Thìn, Tuất, Sửu, Mùi, Tỵ, Hợi — chung mục với Văn Xương | §3.17 |
| **Tả Phụ** | `NOT_APPLICABLE` | — không chấm theo địa chi | §3.19 |
| **Hữu Bật** | `NOT_APPLICABLE` | — không chấm theo địa chi | §3.19 |
| **Thiên Hình** | `ADOPTED` | Dần, Thân, Mão, Dậu — còn lại hãm | §3.31 |
| **Thiên Diêu** | `ADOPTED` | Dần, Mão, Dậu, Tuất — **bảng riêng** | §3.32 |

Cả sáu sao được nhận đều an tới **đủ 12 địa chi**, nên mỗi sao có đủ 12 ô. `selftest()` chứng minh
điều đó trên lá số thật chứ không tin vào bảng này.

### 2.5 Bảng thua được giữ lại để đối chiếu, không trộn vào runtime

Quy tắc là **một truyền thống từ đầu tới cuối**, nên bảng nào thua thì được **công bố**, không được
pha vào ô. Tất cả nằm ở `FR_AUX_POSITIONAL_STRENGTH_ALT_v1.0` và engine không bao giờ đọc grade từ
đó.

| Ô | Bảng đang dùng (TTL) | Cách đọc khác | Cách đọc khác ấy là của ai |
| - | -------------------- | ------------- | -------------------------- |
| Địa Không, Địa Kiếp ở **Dần, Thân** | Đắc | **Hãm** | Dòng chỉ cho đắc địa ở Tỵ và Hợi |
| Văn Xương ở **Dậu** | Hãm | **Đắc** | Bảng chấm Xương theo kim cục (Tỵ Dậu Sửu) |
| Văn Xương ở **Tuất** | Đắc | **Hãm** | Cùng bảng kim cục ấy (hãm ở hỏa cục Dần Ngọ Tuất) |
| Văn Khúc ở **Thân, Tý** | Hãm | **Đắc** | Bảng chấm Khúc theo thủy cục (Thân Tý Thìn) vì Khúc hành thủy |
| Thiên Hình ở **Thân** | Đắc | **Hãm** | Dòng Trung Châu (đắc Dần Mão Dậu Tuất) |
| Thiên Hình ở **Tuất** | Hãm | **Đắc** | Cùng dòng Trung Châu ấy |
| Thiên Diêu ở **Thân** | Hãm | **Đắc** | Dòng cho Diêu dùng chung bảng với Hình |
| Thiên Diêu ở **Tuất** | Đắc | **Hãm** | Cùng dòng ấy |

Bảng "Tả Hữu sáng ở tứ mộ" **không** nằm trong cột đối chiếu, vì cột đối chiếu chỉ được nói về ô mà
bảng đang dùng có chấm — mà Tả Hữu thì không có ô nào. Nó được ghi ở §2.3 trên, đúng chỗ của nó.

### 2.6 Hai bảng, và vì sao **không** gộp

| Bảng | Sao | reviewStatus |
| ---- | --- | ------------ |
| `FR_AUX_POSITIONAL_STRENGTH_v1.0` | Kình Dương, Đà La, Hỏa Tinh, Linh Tinh | `SOURCE_PENDING` |
| `VI_THAI_THU_LANG_AUX_v1.0` | Địa Không, Địa Kiếp, Văn Xương, Văn Khúc, Thiên Hình, Thiên Diêu | `PARTIALLY_VERIFIED` |

Bốn sát tinh **ở lại bảng do sản phẩm chọn theo một quyết định sản phẩm minh thị**. Hai bảng không
được gộp, và đây là chỗ phải nói thẳng — xem §7.1 *canonical drift*: chính tác phẩm được chọn chấm
**Hỏa Tinh và Linh Tinh khác** với bảng đang chạy. `tuvi.AUX_BRIGHTNESS_TABLE_FOR_STAR` nêu đúng
thẩm quyền cho từng sao để không ai phải đoán.

---

## 3. Tám mươi sao **không áp dụng** — và vì sao

Đây là câu trả lời đa số, và nó là một phát hiện chứ không phải một thiếu sót: doctrine Việt ngữ
chấm độ sáng cho chính tinh, lục sát và một nhóm ngắn văn/hình tinh, chứ **không** chấm cho Long
Trì, Tam Thai hay Bác Sĩ. Mỗi sao mang một trong năm lý do:

| Mã | Nghĩa | Số sao |
| -- | ----- | -----: |
| `NO_DOCTRINE` | Không nguồn nào trong dòng sách bộ quy tắc này dựa vào chấm sao này | 40 |
| `POSITION_IS_IDENTITY` | Vị trí **là** danh tính của sao (vòng Thái Tuế, vòng Bác Sĩ, Thiên La/Địa Võng, Thiên Thương/Thiên Sứ) | 28 |
| `OWN_SCALE` | Vòng Tràng Sinh **đã là** một thang trạng thái 12 bậc; chấm thêm là đếm hai lần | 12 |
| `NO_DISCRIMINATION` | Grade sẽ như nhau ở mọi địa chi sao đó tới được, nên không tách được hai lá số | 7 |
| `GRADED_OTHERWISE` | Doctrine chấm sao này theo thứ khác (ngày/đêm, sao đi kèm) | 5 |

`GRADED_OTHERWISE` tăng từ 3 lên **5** ở v1.1: Tả Phụ và Hữu Bật gia nhập nhóm này, vì tác phẩm được
chọn chấm chúng theo sao đi kèm chứ không theo địa chi (§2.3).

Ba nhóm đáng nói riêng:

* **Vòng Tràng Sinh (12).** Trường Sinh, Đế Vượng, Suy, Tuyệt… **là tên của trạng thái**, không phải
  sao mang trạng thái. Đặt một thang miếu/hãm lên trên là đếm hai lần cùng một sự việc. Nghĩa của
  vòng này cũng đã thuộc về `product_interpretation.TRANG_SINH_RULES`.
* **Vòng Thái Tuế (12) và vòng Bác Sĩ (12).** An theo chi năm / theo Lộc Tồn, nên vị trí là danh
  tính: Thái Tuế luôn ở chi năm, Tuế Phá luôn xung. Một bảng độ sáng ở đây không phân biệt được hai
  lá số nào.
* **`NO_DISCRIMINATION` (7).** Thiên Mã chỉ tới tứ sinh; Đào Hoa chỉ tới tứ chính; Hoa Cái, Quả Tú
  chỉ tới tứ mộ; Cô Thần, Kiếp Sát chỉ tới tứ sinh; Phá Toái chỉ tới ba chi. **"Đào Hoa cư tứ chính"
  là mệnh đề *vị trí*, không phải mệnh đề *cường độ*** — và nếu chấm cả bốn ô như nhau thì bảng ấy
  không nói được gì mà lá số chưa nói.

Một trường hợp đáng ghi: **Thiên Không** (an cạnh Thái Tuế) không có bảng độ sáng, và **không phải**
Địa Không. Mượn bảng của Địa Không sang đây là một nhầm lẫn tên gọi có thật.

---

## 4. Điều kiện hoá — vào đúng cơ chế đã có

### 4.1 Grade là *modifier*, không phải điểm số

Ba tính chất giữ cho độ sáng chính tinh là modifier chứ không phải fortune score đều được giữ
nguyên ở đây:

* dùng lại đúng ba band `STRONG / NEUTRAL / WEAK` của `product_interpretation.BRIGHTNESS_BANDS` —
  không có từ vựng thứ hai;
* **`core` không bao giờ bị điều kiện hoá.** Chỉ hai vế `favourable` / `difficult` đổi theo band.
  Kình Dương ở Thìn và Kình Dương ở Tý là **cùng một sao**; cái đổi là mức dễ và giá phải trả khi
  thiên hướng ấy hiện ra;
* **mọi band đều giữ đủ hai mặt.** `AuxStar.__post_init__` từ chối một band chỉ khai một vế, đúng
  như nó vẫn từ chối một sao INTERPRETABLE chỉ có một vế. Một band `WEAK` chỉ còn mặt hại chính là
  chỗ "Hãm = xấu" sẽ lẻn vào, và nó sẽ trông rất hợp lý lúc lẻn vào.

### 4.2 Vì sao **không** mở `product_interpretation.py:1687`

Bản audit trước đề nghị nới vòng lặp ở `:1687` để `PR_BRIGHTNESS_*` gắn được vào một firing phụ
tinh. **Không làm**, và đây là lý do:

`PR_BRIGHTNESS_*` chỉ nổ **kèm** một firing mà nó `modifies`, và những firing ấy là
`PR_STAR_AT_MENH_*` — chỉ tồn tại cho chính tinh. Muốn gắn vào phụ tinh thì phải tạo một họ rule
`PR_AUX_STAR_AT_MENH_*` mới. Nhưng nghĩa của phụ tinh **đã có chủ**: `aux_stars.py` sở hữu nó, và
docstring của chính module ấy cấm việc "publishing a second answer for the same star". Thêm họ rule
đó là dựng người chủ thứ hai cho cùng một sao — tức là **thêm architecture**, đúng thứ đề bài nói
không.

Cơ chế modifier đang chạy cho phụ tinh là `aux_stars`: `ROLE_MODIFIER`, `by_axis`, và bây giờ
`by_state`. Độ sáng đi vào đúng đó.

### 4.3 Câu in ra nói rõ điều kiện

`palace_mechanism.TPL_AUX_BOTH_SIDES_STATE`:

> Ở vị trí này, **Kình Dương** ở mức **Miếu** — mức sáng nói về cách biểu hiện, không phải tốt hay
> xấu. Khi biểu hiện thuận, Kình Dương nghiêng về …; khi lệch, …

Caveat §25 đi **trong cùng một câu** với grade, không phải ở chú thích: chữ "Hãm" đọc trơ trọi chính
là chỗ bẹt hoá mà app này từ chối ở mọi nơi khác, và một caveat cách đó một dòng là caveat mắt sẽ
lướt qua.

---

## 5. BEFORE / AFTER trên lá số thật

Lấy từ `tools/check_fate_reader_aux_stars.py` §7c — in ra chứ không chỉ assert, vì cả điểm của thay
đổi này là người đọc **thấy được** điều kiện.

**Kình Dương tại Phúc Đức (Dậu — Hãm), sinh 02/08/1990**

| | |
| - | - |
| nghĩa nền (không đổi) | Đời sống bên trong có một cạnh sắc: xử lý thẳng và nhanh, kèm chỗ dễ va |
| **BEFORE** thuận | *quyết đoán, dám cắt phần thừa và dám chịu phần khó* ← **đây là bản đọc của miếu địa, in ở hãm địa** |
| **AFTER** thuận | chỗ vướng chỉ đúng phần cần rèn, và cách xử lý học được ở đây thường bền hơn |
| **BEFORE** lệch | dễ va chạm, dễ làm tổn hao vì đi quá thẳng và quá nhanh |
| **AFTER** lệch | cạnh sắc khó nhắm nên hay va vào chỗ không định va, và tốn thêm một lượt để gỡ |

**Kình Dương tại Tật Ách (Mùi — Miếu), sinh 12/03/1987**

| | |
| - | - |
| nghĩa nền (không đổi) | Nền sức khỏe có nhịp gắt: dùng sức theo lối dứt điểm… |
| **AFTER** thuận | quyết đoán, dám cắt phần thừa và dám chịu phần khó; **cạnh sắc ấy nhắm được vào đúng chỗ cần cắt** |
| **AFTER** lệch | vì nhắm được nên cũng dễ dùng quá tay, và chỗ va thường nằm ngay chỗ đã cố ý đi thẳng |

Hai ô trên là toàn bộ luận điểm: cùng một sao, cùng một nghĩa nền, hai bản đọc khác nhau — và trước
thay đổi này cả hai đều nhận **bản đọc thứ hai**.

**Đà La tại Mệnh (Mùi — Miếu), sinh 02/08/1990**

* AFTER thuận: *độ ì thành sức bền: phần dai thì giữ được tới cùng và ít bị lung lay*
* AFTER lệch: *vì giữ được nên cũng dễ giữ cả phần đáng bỏ, và chỗ chậm dần thành nếp*

**Đà La tại Nô Bộc (Tỵ — Hãm), sinh 12/03/1987**

* AFTER thuận: *phần vướng chỉ ra đúng chỗ cần dọn, và cách gỡ đã học thì dùng lại được*
* AFTER lệch: *dễ dây dưa ở khúc giữa, nên cùng một phần đó tốn thêm một lượt mới xong*

**Hỏa Tinh tại Thiên Di (Ngọ — Miếu) vs (Sửu — Bình)**

* Miếu, thuận: *nhịp mạnh ấy mở được thế bí, và cái đà tạo ra thường đủ để đi tiếp*
* Bình, thuận: *nhịp bốc vừa phải nên còn chỗ chủ động chọn lúc dùng*
* Bình, lệch: *vì không nổi bật nên phải cố ý mới thành đà; để tự nhiên thì tắt sớm*

**Linh Tinh tại Tài Bạch (Mão — Đắc) vs Phụ Mẫu (Sửu — Bình)**

* Đắc, thuận: *phần đọng lại thành sức ngầm: giữ được lâu mà không cần phô ra*
* Bình, thuận: *mức đọng vừa phải nên còn kịp nói ra trước khi nó thành nếp*

Chú ý cả bốn ô **Hãm** ở trên đều vẫn có một vế thuận thật. Đó là ràng buộc, không phải văn phong.

---

## 6. Cái gì kiểm được, và kiểm ở đâu

`tools/check_fate_reader_aux_stars.py` §7, §7b, §7c — chạy trên 8 lá số thật:

| Kiểm | Vì sao |
| ---- | ------ |
| 90/90 sao có đúng một phân loại | Một sao không phân loại là một sao bị lãng quên chứ không phải bị từ chối |
| Bảng chỉ chấm sao mà audit đã nhận, và ngược lại | Nếu không, bảng lặng lẽ trở thành nơi ra quyết định thay cho audit |
| Mỗi sao đã nhận được chấm **đúng** tập địa chi nó tới được | Thiếu ô = fallback thầm lặng; thừa ô = trang trí trông giống doctrine |
| Không sao đã nhận nào xuất hiện trên lá số thật mà không có grade | Đây là đường mà bản đọc vô điều kiện quay lại |
| `core` giống hệt nhau ở mọi band | Điều kiện hoá chạm vào nghĩa nền là đã thành một sao khác |
| Mỗi band cho một cặp biểu hiện **khác nhau** | Hai band cùng một câu nghĩa là bảng không phân biệt được gì |
| Mỗi band giữ **đủ hai mặt** | Chỗ "Hãm = xấu" sẽ lẻn vào |
| 65 sao chưa được nhận đọc **y hệt** dù có truyền grade | Thay đổi là điều kiện hoá 4 sao, không phải đụng vào 90 sao |
| Cột đối chiếu công bố ít nhất một ô | Một bất đồng không ai thấy là một bất đồng bị giấu |

`aux_star_positional.selftest()` kiểm cùng những bất biến ấy ở mức module và chạy trong cả hai check
tool.

---

## 7. Chưa làm, và cố ý

| # | Việc | Vì sao dừng |
| - | ---- | ----------- |
| 1 | ~~Nhận bảng cho Không / Kiếp / Xương / Khúc~~ | **Đã làm ở v1.1** — bằng cách chọn một truyền thống chứ không bằng cách phân xử từng ô. Xem §2. |
| 2 | Khóa nguồn tới **ấn bản in + số trang** | `VI_THAI_THU_LANG_AUX_v1.0` đang là `PARTIALLY_VERIFIED`: đã khóa tác giả, tác phẩm và số mục, chưa cầm bản in. Một số trang bịa ra tệ hơn một khoảng trống đã khai. |
| 3 | Cho `PR_BRIGHTNESS_*` gắn vào firing phụ tinh | §4.2 — cần một họ rule mới, tức là người chủ thứ hai cho cùng một sao. |
| 4 | Đưa độ sáng phụ tinh vào tầng cách cục / định phẩm | Phase 3B nói rõ độ sáng bị chặn khỏi mọi phán định tồn tại; việc này không đổi điều đó. |
| 5 | Gộp hai bảng phụ tinh làm một | §7.1 — không gộp được mà không nói dối về provenance của bốn ô. Cần một quyết định sản phẩm, không phải một lần refactor. |

### 7.1 Canonical drift — phải nói thẳng

Chọn `VI_THAI_THU_LANG_AUX_v1.0` làm thẩm quyền cho phụ tinh làm lộ ra hai chỗ mà **bảng do sản
phẩm chọn đang chạy không trùng với chính tác phẩm ấy**. Bốn sát tinh được giữ nguyên theo quyết
định sản phẩm minh thị, nên đây là ghi nhận chứ không phải đề xuất sửa — nhưng im lặng về nó thì
đúng bằng việc giả vờ hai bảng là một.

| Sao | Bảng đang chạy (`FR_AUX_POSITIONAL_STRENGTH_v1.0`) | Tác phẩm được chọn (§3.14 / §3.16) | Mức lệch |
| --- | -------------------------------------------------- | ----------------------------------- | -------- |
| Kình Dương, Đà La | **Miếu** ở tứ mộ, Hãm ở phần còn lại | "**Đắc địa**: Thìn, Tuất, Sửu, Mùi" — cùng đúng những ô ấy | **Cùng ô, lệch một bậc tên gọi.** Cả Miếu và Đắc đều rơi vào băng `STRONG`, nên **không câu nào đang in đổi nghĩa**. |
| Hỏa Tinh, Linh Tinh | 4 băng theo tam hợp cục: Miếu (Dần Ngọ Tuất), Đắc (Hợi Mão Mùi), Bình (Tỵ Dậu Sửu), Hãm (Thân Tý Thìn) | "**Đắc địa**: Dần, Mão, Thìn, Tỵ, Ngọ" — một dải liền, hai băng | **Lệch thật.** Ví dụ Thìn: bảng đang chạy cho **Hãm**, tác phẩm cho **Đắc** — ngược băng. |

Nói cho rõ mức: chỗ lệch **không** làm sai bất kỳ ô nào của sáu sao mới, vì sáu sao ấy lấy nguyên từ
tác phẩm. Nó chỉ có nghĩa là câu "sản phẩm chấm phụ tinh theo Vân Đằng Thái Thứ Lang" **chưa đúng
cho toàn bộ mười sao**, và `tuvi.AUX_BRIGHTNESS_TABLE_FOR_STAR` tồn tại chính để không ai phải suy
ra điều đó.

Ba đường đi tiếp, cần người quyết:

1. **Giữ nguyên** (đang chọn) — hai bảng, hai thẩm quyền, khai báo rõ ràng.
2. **Chuyển Hỏa/Linh sang bảng của tác phẩm** — nhất quán tuyệt đối, nhưng đổi grade trên lá số thật
   và làm mất bốn băng mịn hơn mà bảng hiện tại đang có.
3. **Đổi tên grade của Kình/Đà từ Miếu sang Đắc** — rẻ, đúng chữ nguồn hơn, và **không đổi câu nào**
   vì cùng băng. Đây là bước nhỏ nhất nếu muốn thu hẹp drift.
