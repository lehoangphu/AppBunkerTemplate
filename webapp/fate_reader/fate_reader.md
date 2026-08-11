# Fate Reader — rebuild spec

An interactive Vietnamese **tử vi** (Tử Vi Đẩu Số / Zi Wei Dou Shu) reader. A user enters their birth
date, hour and gender — by typing or by voice — confirms or edits it, then gets a computed twelve-
palace chart with a plain-language summary to verify it is theirs, an AI reading across six life
aspects and every đại vận, and an "Đối thoại với AI" panel to ask questions about the chart.

This document describes the app in enough detail to rebuild it from scratch. It is mirrored to
`Q:\g\documentation\fate_reader.md`; keep both identical when behaviour changes.

## File map

```
webapp/fate_reader/
  __init__.py                       # blueprint (/fate_reader), index route, registers the API
  api.py                            # JSON API: /config, /api/chart, /api/interpret, /api/dai-van, /api/chat
  lunar.py                          # solar -> lunar conversion (Hồ Ngọc Đức), year can-chi
  tuvi.py                           # the chart engine: palaces, stars, cục, đại vận, ngũ hành
  llm.py                            # Azure OpenAI gpt-5.6-terra: aspect + đại vận readings, chat
  fate_reader.md                    # this file
  templates/fate_reader/index.html  # the single-page UI (three steps)
  static/css/fate_reader.css        # all styling, prefixed .fr-
  static/js/fate_reader.js          # client logic: voice, flow, chart render, AI calls
```

The app has **no database of its own** — it is stateless. The client holds the chart and posts it
back on every AI call, so any worker can serve any request. (The home launcher still records opens in
its own `home_` tables, as for every app.)

## Architecture

Two layers, deliberately separated:

1. **The chart is pure maths and always available.** `lunar.py` turns the Gregorian birth date into a
   lunar date; `tuvi.py` casts the whole chart from it with the classical "an sao" rules. Neither
   touches the network, so `/api/chart` never fails for want of a service.
2. **The reading is an optional AI layer on top.** `llm.py` asks gpt-5.6-terra to interpret the
   *computed* chart in Vietnamese. Per the platform degradation rule, when terra is unconfigured the
   whole reading capability disables itself: `/config` reports `ai: false`, the client hides the
   reading buttons and the chat box, and the raw chart still renders in full.

terra is chosen because its credentials (`AZURE_OPENAI_TERRA_*`) are among the few set on the App
Service, so the reading works in production with no extra configuration. The key never leaves the
server.

### Why the chart maths is worth trusting

The engine implements the standard algorithm, verified against published "an sao" tables:

- **Lunar conversion** — the well-known Hồ Ngọc Đức astronomical algorithm (new-moon + sun-longitude),
  timezone UTC+7. Pure Python, no dependency.
- **Palaces (cung)** — Mệnh = `(month + 1 − hourBranch) mod 12`, Thân = `(month + 1 + hourBranch) mod
  12`. The twelve palaces are named counter-clockwise from Mệnh (`Mệnh, Phụ Mẫu, Phúc Đức, Điền Trạch,
  Quan Lộc, Nô Bộc, Thiên Di, Tật Ách, Tài Bạch, Tử Tức, Phu Thê, Huynh Đệ`). Each palace's can comes
  from Ngũ Hổ Độn off the birth-year stem.
- **Ngũ Hành Cục** — the nạp âm element of the Mệnh palace's can-chi (Thủy→2, Mộc→3, Kim→4, Thổ→5,
  Hỏa→6).
- **Fourteen major stars** — Tử Vi is placed from the cục and lunar day by the classic deficit method
  (verified against the Thủy Nhị Cục table); Thiên Phủ mirrors it across the Dần–Thân axis
  (`(4 − TửVi) mod 12`); the two series then fan out at their fixed offsets.
- **Auxiliary stars** — Lộc Tồn / Kình Dương / Đà La and Thiên Khôi / Thiên Việt from the year stem,
  Văn Xương / Văn Khúc from the hour, Tả Phụ / Hữu Bật from the month, and the Tứ Hóa (Lộc/Quyền/Khoa/
  Kỵ) attached to whichever palace holds their target star.
- **Đại vận** — ten-year periods starting at the Mệnh palace at age = cục, moving forward for dương
  nam / âm nữ and backward for âm nam / dương nữ (yang = even year stem).
- **Ngũ hành balance & highlights** — tallies the five elements across all star natures plus the cục,
  names the strongest/weakest, and seeds a one-line personality note from the Mệnh stars. This is the
  "does this chart feel like me?" check that most often exposes a **wrong birth hour**.

## Routes

All under the `fate_reader` blueprint, prefix `/fate_reader`.

| Method | Path | Purpose | Success | Failure |
| ------ | ---- | ------- | ------- | ------- |
| GET  | `/fate_reader/` | The single-page app | 200 HTML | — |
| GET  | `/fate_reader/config` | Capability probe | 200 `{ai, aspects[]}` | — |
| POST | `/fate_reader/api/chart` | Cast a chart | 200 `{birth, chart}` | 400 `invalid_request` |
| POST | `/fate_reader/api/interpret` | Six-aspect reading | 200 `{aspects{}}` | 400 · 502 `llm` · 503 `unavailable` |
| POST | `/fate_reader/api/dai-van` | Đại vận reading | 200 `{text}` | 400 · 502 · 503 |
| POST | `/fate_reader/api/chat` | Answer a question | 200 `{answer}` | 400 · 502 · 503 |

### `POST /api/chart`

Body: `{ "day": int, "month": int, "year": int, "hour": 0–23, "gender": "nam"|"nữ" }`. Validates ranges
(year 1900–2100) and normalises gender. Returns the full chart object: `lunar`, `cuc`/`cucName`,
`menh`, `than`, `palaces[]` (each with `name`, `branchName`, `can`, `stars[]` of `{name, kind}` where
`kind` ∈ `chính`/`phụ`/`hóa`, and `isThan`), `daiVan[]`, `elementBalance`, `highlights`.

### `POST /api/interpret` · `/api/dai-van` · `/api/chat`

Each takes `{ "chart": <the chart object from /api/chart> }`; `/api/chat` also takes `question` and an
optional `history[]` of `{role, content}`. When terra is unconfigured they return **503**
`unavailable`; on a model/transport failure, **502** `llm`. The client renders the message and leaves
the raw chart intact.

## The UI (three steps)

`index.html` is one page with three `.fr-step` sections toggled by `hidden`; `fate_reader.js` drives
them.

1. **Input** — a date picker, an hour `<select>` (twelve giờ với khung thời gian), a gender select, and
   a **"Nói thông tin"** voice button. Voice uses the browser `SpeechRecognition` (`vi-VN`); the
   spoken transcript is parsed for ngày/tháng/năm/giờ + nam/nữ and dropped into the fields. Voice is
   **progressive** — when the API is missing, the mic buttons hide and typing still works.
2. **Confirm/Edit** — echoes the captured data for the user to confirm. "Chỉnh sửa" reveals dropdowns
   (ngày, tháng, năm, giờ, giới tính) *and* a voice re-entry button, so a correction can be spoken or
   picked. "Đúng rồi, lập lá số" casts the chart.
3. **Chart & readings** — a summary grid (âm lịch + năm can-chi, cục & Mệnh/Thân, ngũ hành chips with
   the strongest highlighted, a personality line, and an explicit *"kiểm chứng giờ sinh"* card), the
   traditional 4×4 địa bàn (each palace positioned by its branch, Mệnh outlined, Thân badged, Tứ Hóa
   in the accent colour), and three reading panels: **Luận giải theo khía cạnh** (six aspects on
   demand), **Tử vi theo đại vận** (every period, oldest→last), and **Đối thoại với AI** (a chat box,
   optionally spoken). "Lập lá số khác" returns to step 1.

The 4×4 grid maps each branch to a fixed cell (Tỵ top-left … Hợi bottom-right), with a 2×2 centre
holding the identity summary — the classic layout.

## Environment variables

Only the shared terra credentials, read server-side; no new variables are introduced.

| Variable | Purpose | Set where |
| -------- | ------- | --------- |
| `AZURE_OPENAI_TERRA_ENDPOINT` | terra v1 Responses endpoint | `.env`, App Service |
| `AZURE_OPENAI_TERRA_KEY` | terra api-key | `.env`, App Service |
| `AZURE_OPENAI_TERRA_DEPLOYMENT` | terra deployment name | `.env`, App Service |

All three are already on the App Service, so the reading works in production out of the box. Voice
needs **no** server configuration — it is a browser capability.

## Degradation matrix

| Condition | Effect |
| --------- | ------ |
| terra unconfigured / unreachable | `/config` `ai:false`; reading buttons + chat hidden; a note explains it; the computed chart still renders fully. AI routes return 503/502, never 500. |
| Browser without `SpeechRecognition` | Mic buttons hidden; a hint tells the user to type. Everything else works. |
| Invalid birth data | `/api/chart` → 400 with a Vietnamese message; the input step shows it inline. |
| Database down | Irrelevant to this app — it uses no database of its own. Only the launcher's open-count degrades, per platform. |

## Known gaps / non-goals

- The chart is a **basic** one: fourteen chính tinh, the most important phụ tinh and Tứ Hóa, cục, đại
  vận and ngũ hành. It does not place the full set of vòng Trường Sinh / tiểu hạn / lưu niên stars, nor
  compute tiểu vận within a đại vận. The Canh-year Tứ Hóa and the exact Tài/Quan naming order follow
  one common school; other schools differ.
- Voice parsing is best-effort on the browser transcript; the confirm step exists precisely so the
  user fixes anything misheard.
- Interpretation quality depends on terra; the app never invents stars — it feeds the model only the
  computed chart.
