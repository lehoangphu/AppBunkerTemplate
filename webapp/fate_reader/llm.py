"""Interpretation and dialogue for Fate Reader, over Azure OpenAI gpt-5.6-terra.

The chart itself (``tuvi.py``) is pure maths and always available. This module is the *reading* on top
of it: it asks terra to interpret the computed chart in Vietnamese — first by life aspect (tính cách,
công việc, sức khỏe, hôn nhân, bạn bè, gia đình), then by đại vận — and to answer follow-up questions
in the "Đối thoại với AI" panel, explaining terms the reader does not understand.

terra is chosen because its credentials are among the few set on the App Service, so the reading works
in production with no extra configuration; the key never leaves the server. Following the platform
rule, the whole capability disables itself cleanly when terra is unconfigured: :func:`is_enabled` is
false, the client hides the reading controls, and the routes report it rather than 500-ing — the raw
chart still renders.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

_ENDPOINT_VAR = "AZURE_OPENAI_TERRA_ENDPOINT"
_KEY_VAR = "AZURE_OPENAI_TERRA_KEY"
_DEPLOYMENT_VAR = "AZURE_OPENAI_TERRA_DEPLOYMENT"

_TIMEOUT_SECONDS = 45
_MAX_OUTPUT_TOKENS = 3000

_ASPECTS = [
    ("tong_quan", "Tính cách tổng quan"),
    ("cong_viec", "Công việc & sự nghiệp"),
    ("suc_khoe", "Sức khỏe"),
    ("hon_nhan", "Hôn nhân & tình duyên"),
    ("ban_be", "Bạn bè & giao tiếp"),
    ("gia_dinh", "Gia đình"),
]

_BASE_PERSONA = (
    "Bạn là một nhà nghiên cứu Tử Vi Đẩu Số người Việt, uyên bác nhưng thân thiện. "
    "Bạn luận giải dựa CHÍNH XÁC trên dữ liệu lá số được cung cấp (vị trí các cung, chính tinh, "
    "phụ tinh, tứ hóa, ngũ hành cục, đại vận). Luôn viết bằng tiếng Việt tự nhiên, rõ ràng, "
    "tránh mê tín cực đoan hay lời lẽ gây hoang mang; trình bày như một góc nhìn tham khảo để "
    "người xem tự chiêm nghiệm. Không bịa thêm sao không có trong lá số."
)

# The English persona mirrors the Vietnamese one so an English reader gets the same grounded,
# non-alarming reading. The chart brief handed to the model stays in Vietnamese (the star names are
# Vietnamese proper nouns); the persona is what makes the model answer in the reader's language.
_BASE_PERSONA_EN = (
    "You are a learned but friendly researcher of Tử Vi Đẩu Số (Zi Wei Dou Shu), the Vietnamese "
    "form of Purple Star astrology. You interpret STRICTLY from the chart data provided (palace "
    "positions, major and minor stars, the four transformations/tứ hóa, the element phase/ngũ hành "
    "cục, and the major periods/đại vận). Always write in clear, natural English, avoiding extreme "
    "superstition or alarming language; present it as a reference perspective for the reader to "
    "reflect on. Do not invent stars that are not in the chart."
)

_ASPECT_LABELS_EN = {
    "tong_quan": "Overall personality",
    "cong_viec": "Career & work",
    "suc_khoe": "Health",
    "hon_nhan": "Marriage & romance",
    "ban_be": "Friends & communication",
    "gia_dinh": "Family",
}


def _norm_lang(lang: str) -> str:
    """Normalise any language hint to the two the app supports: English or (default) Vietnamese."""
    return "en" if str(lang or "").strip().lower().startswith("en") else "vi"


class LLMError(RuntimeError):
    """Raised when the model cannot be reached or returns nothing usable."""


def endpoint() -> str | None:
    return (os.environ.get(_ENDPOINT_VAR, "").strip()) or None


def _key() -> str | None:
    return (os.environ.get(_KEY_VAR, "").strip()) or None


def deployment() -> str | None:
    return (os.environ.get(_DEPLOYMENT_VAR, "").strip()) or None


def is_enabled() -> bool:
    return bool(endpoint() and _key() and deployment())


def aspects() -> list[dict]:
    return [{"key": key, "label": label} for key, label in _ASPECTS]


def _chart_brief(chart: dict) -> str:
    """A compact textual snapshot of the chart for the model to reason over."""
    lunar = chart["lunar"]
    lines = [
        f"Giới tính: {chart['gender']}.",
        f"Ngày sinh âm lịch: {lunar['day']}/{lunar['month']}/{lunar['year']} "
        f"(năm {lunar['yearName']}){' - tháng nhuận' if lunar.get('leap') else ''}.",
        f"Giờ sinh: {chart['hourName']}.",
        f"Ngũ hành cục: {chart['cucName']}.",
        f"Cung Mệnh tại {chart['menh']['branchName']}, cung Thân tại {chart['than']['branchName']}.",
    ]
    ban_menh = chart.get("banMenh")
    if ban_menh:
        lines.append(f"Bản mệnh (nạp âm): {ban_menh['name']} — hành {ban_menh['element']}.")
    can_luong = chart.get("canLuong")
    if can_luong:
        lines.append(f"Cân lượng (cân xương): {can_luong.get('text', '')}.")
    if chart.get("menhChu") or chart.get("thanChu"):
        lines.append(
            f"Sao chủ Mệnh: {chart.get('menhChu', '')}; sao chủ Thân: {chart.get('thanChu', '')}."
        )
    if chart.get("laiNhanCung"):
        lines.append(f"Lai nhân cung: {chart['laiNhanCung']}.")
    view = chart.get("viewYear")
    if view:
        lines.append(
            f"Năm xem: {view['yearName']} ({view['year']}), {view['age']} tuổi — sao có tiền tố "
            "'L.' là lưu tinh của năm này."
        )
    pillars = chart.get("pillars")
    if pillars:
        lines.append(
            "Tứ trụ (bát tự): " + ", ".join(f"{p['label']} {p['name']}" for p in pillars) + "."
        )
    lines.append("Các cung và sao:")
    for palace in chart["palaces"]:
        star_names = ", ".join(
            s["name"] + (f" ({s['bright']})" if s.get("bright") else "") for s in palace["stars"]
        ) or "vô chính diệu"
        than = " [an Thân]" if palace.get("isThan") else ""
        dh = palace.get("daiHan")
        dh_note = f" [đại hạn {dh['startAge']}-{dh['endAge']}]" if dh else ""
        lines.append(f"- {palace['name']} ({palace['branchName']}){than}{dh_note}: {star_names}")
    balance = chart["elementBalance"]
    lines.append(
        "Ngũ hành (từ bát tự): " + ", ".join(f"{k} {v}" for k, v in balance["counts"].items())
        + (". Đặc điểm: " + ", ".join(balance["notes"]) if balance["notes"] else "")
    )
    rules = chart.get("ruleset")
    if isinstance(rules, dict):
        note = (rules.get("notes") or {}).get("vi") or ""
        if note:
            # Tell the model which ruleset produced the placements so it interprets *this* chart's
            # rules and does not silently reconcile a conflicting tradition (per the source guidance).
            lines.append(f"Bộ quy tắc an sao: {rules.get('id', '')} — {note}")
    return "\n".join(lines)


def interpret_aspects(chart: dict, lang: str = "vi") -> dict:
    """Interpret the chart across the six life aspects; returns ``{key: text}``."""
    lang = _norm_lang(lang)
    brief = _chart_brief(chart)
    keys = ", ".join(f'"{k}"' for k, _ in _ASPECTS)
    if lang == "en":
        labels = "; ".join(f"{k} = {_ASPECT_LABELS_EN[k]}" for k, _ in _ASPECTS)
        instructions = (
            _BASE_PERSONA_EN
            + " Interpret the chart across six life aspects. Return ONLY a single valid JSON "
            + f"object with exactly these keys: {keys}. Meaning of the keys: {labels}. "
            + "Each value is a 3-5 sentence paragraph in English interpreting that aspect. "
            + "Add nothing outside the JSON object."
        )
    else:
        labels = "; ".join(f"{k} = {label}" for k, label in _ASPECTS)
        instructions = (
            _BASE_PERSONA
            + " Hãy luận giải lá số theo sáu khía cạnh. Trả về DUY NHẤT một đối tượng JSON hợp lệ, "
            + f"với đúng các khóa: {keys}. Ý nghĩa các khóa: {labels}. "
            + "Mỗi giá trị là một đoạn văn 3-5 câu tiếng Việt luận giải khía cạnh đó. "
            + "Không thêm chữ nào ngoài đối tượng JSON."
        )
    raw = _respond(instructions, brief, _MAX_OUTPUT_TOKENS)
    data = _parse_json_object(raw)
    result = {}
    for key, label in _ASPECTS:
        value = data.get(key)
        result[key] = value.strip() if isinstance(value, str) and value.strip() else ""
    if not any(result.values()):
        raise LLMError("Mô hình không trả về nội dung luận giải hợp lệ.")
    return result


def interpret_dai_van(chart: dict, lang: str = "vi") -> str:
    """A running interpretation of every đại vận from first to last."""
    lang = _norm_lang(lang)
    brief = _chart_brief(chart)
    periods = "\n".join(
        f"- Đại vận {p['index']} ({p['startAge']}-{p['endAge']} tuổi), cung {p['palace']} "
        f"tại {p['branchName']}: {', '.join(p['stars']) or 'vô chính diệu'}"
        for p in chart["daiVan"]
    )
    if lang == "en":
        instructions = (
            _BASE_PERSONA_EN
            + " Interpret EACH major period (đại vận) in order, from the first to the last. "
            + "For each one, write 2-3 sentences on the main trend of that period. "
            + "Present it as a list, each item starting with the age range, e.g. '5-14 years old:'. "
            + "Write in English, do not use JSON, and add no extra headings."
        )
    else:
        instructions = (
            _BASE_PERSONA
            + " Hãy luận giải TỪNG đại vận theo thứ tự từ đại vận đầu tiên đến cuối cùng. "
            + "Với mỗi đại vận, viết 2-3 câu về xu hướng chính của giai đoạn đó. "
            + "Trình bày dạng danh sách, mỗi mục bắt đầu bằng khoảng tuổi, ví dụ '5-14 tuổi:'. "
            + "Viết bằng tiếng Việt, không dùng JSON, không thêm tiêu đề thừa."
        )
    return _respond(instructions, brief + "\n\nCác đại vận:\n" + periods, _MAX_OUTPUT_TOKENS)


def answer_question(chart: dict, question: str, history: list[dict], lang: str = "vi") -> str:
    """Answer a free-form question about the chart, grounded in its data."""
    lang = _norm_lang(lang)
    question = (question or "").strip()
    if not question:
        raise LLMError("Chưa có câu hỏi nào." if lang != "en" else "No question was asked.")
    brief = _chart_brief(chart)
    convo = ""
    for turn in (history or [])[-8:]:
        if lang == "en":
            role = "Reader" if turn.get("role") == "user" else "You"
        else:
            role = "Người xem" if turn.get("role") == "user" else "Bạn"
        text = (turn.get("content") or "").strip()
        if text:
            convo += f"{role}: {text}\n"
    if lang == "en":
        instructions = (
            _BASE_PERSONA_EN
            + " The reader is chatting with you about their chart. Answer directly and clearly; if "
            + "they ask about a term or a star name, explain it plainly and relate it to their "
            + "chart. Answer in English, 2-6 sentences, no JSON."
        )
        user = f"CHART:\n{brief}\n\n"
        if convo:
            user += f"EARLIER CONVERSATION:\n{convo}\n"
        user += f"QUESTION: {question}"
    else:
        instructions = (
            _BASE_PERSONA
            + " Người xem đang trò chuyện với bạn về lá số của họ. Trả lời trực tiếp, dễ hiểu; nếu họ "
            + "hỏi về một thuật ngữ hay tên sao, hãy giải thích rõ ràng và liên hệ với lá số của họ. "
            + "Trả lời bằng tiếng Việt, 2-6 câu, không dùng JSON."
        )
        user = f"LÁ SỐ:\n{brief}\n\n"
        if convo:
            user += f"HỘI THOẠI TRƯỚC ĐÓ:\n{convo}\n"
        user += f"CÂU HỎI: {question}"
    return _respond(instructions, user, 1500)


def compare_charts(chart_a: dict, chart_b: dict, deterministic: dict, lang: str = "vi") -> str:
    """A narrative reading of how two charts get along, grounded in both charts' data.

    ``deterministic`` is the structured result from :mod:`compare` (score, harmonies, conflicts) —
    handed to the model so its prose agrees with the computed tương hợp / xung khắc rather than
    inventing its own. Returns free text in the reader's language.
    """
    lang = _norm_lang(lang)
    brief_a = _chart_brief(chart_a)
    brief_b = _chart_brief(chart_b)
    harmonies = "; ".join(deterministic.get("harmonies") or []) or "—"
    conflicts = "; ".join(deterministic.get("conflicts") or []) or "—"
    score = deterministic.get("score")
    if lang == "en":
        instructions = (
            _BASE_PERSONA_EN
            + " You are comparing TWO people's charts for compatibility (tương hợp) and conflict "
            + "(xung khắc). A rule engine has already computed the objective relationships; interpret "
            + "them warmly and concretely. Write 4-7 sentences in English: open with the overall fit, "
            + "then the main strengths, then where to be careful, and one practical suggestion. Do not "
            + "contradict the computed points, do not use JSON, and do not invent stars."
        )
        user = (
            f"CHART A (the viewer):\n{brief_a}\n\nCHART B (the other person):\n{brief_b}\n\n"
            f"COMPUTED COMPATIBILITY: {score}%.\nHARMONIES: {harmonies}\nCONFLICTS: {conflicts}"
        )
    else:
        instructions = (
            _BASE_PERSONA
            + " Bạn đang so sánh HAI lá số để xét mức độ tương hợp và xung khắc giữa hai người. "
            + "Một bộ quy tắc đã tính sẵn các mối quan hệ khách quan; hãy luận giải ấm áp và cụ thể. "
            + "Viết 4-7 câu tiếng Việt: mở đầu bằng mức độ hợp tổng quan, rồi các điểm mạnh, rồi điều "
            + "cần lưu ý, và một lời khuyên thiết thực. Không mâu thuẫn với các điểm đã tính, không "
            + "dùng JSON, không bịa thêm sao."
        )
        user = (
            f"LÁ SỐ A (người xem):\n{brief_a}\n\nLÁ SỐ B (người kia):\n{brief_b}\n\n"
            f"MỨC ĐỘ HỢP ĐÃ TÍNH: {score}%.\nĐIỂM TƯƠNG HỢP: {harmonies}\nĐIỂM XUNG KHẮC: {conflicts}"
        )
    return _respond(instructions, user, _MAX_OUTPUT_TOKENS)


def _respond(instructions: str, input_text: str, max_output_tokens: int) -> str:
    url = endpoint()
    key = _key()
    model = deployment()
    if not url or not key or not model:
        raise LLMError("Tính năng luận giải chưa được cấu hình trên máy chủ.")

    body = json.dumps(
        {
            "model": model,
            "instructions": instructions,
            "input": input_text,
            "max_output_tokens": max_output_tokens,
        }
    ).encode("utf-8")

    request = urllib.request.Request(
        url,
        data=body,
        method="POST",
        headers={"Content-Type": "application/json", "api-key": key},
    )

    try:
        with urllib.request.urlopen(request, timeout=_TIMEOUT_SECONDS) as response:
            raw = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            detail = exc.read().decode("utf-8")[:300]
        except Exception:  # noqa: BLE001 — best-effort diagnostics only.
            detail = ""
        raise LLMError(f"Mô hình trả về HTTP {exc.code}. {detail}".strip()) from exc
    except (urllib.error.URLError, OSError, TimeoutError) as exc:
        raise LLMError(f"Không kết nối được tới mô hình: {exc}") from exc

    text = _extract_text(raw)
    if not text:
        raise LLMError("Mô hình không trả về nội dung nào.")
    return text


def _extract_text(raw: str) -> str:
    try:
        data = json.loads(raw)
    except ValueError:
        return ""
    if isinstance(data, dict):
        direct = data.get("output_text")
        if isinstance(direct, str) and direct.strip():
            return direct.strip()
        chunks = []
        for item in data.get("output", []) or []:
            if not isinstance(item, dict):
                continue
            for piece in item.get("content", []) or []:
                if isinstance(piece, dict):
                    value = piece.get("text")
                    if isinstance(value, str) and value.strip():
                        chunks.append(value)
        if chunks:
            return "\n".join(chunks).strip()
    return ""


def _parse_json_object(text: str) -> dict:
    """Pull the first JSON object out of the model's reply, tolerant of stray wrapping."""
    text = (text or "").strip()
    if not text:
        return {}
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return parsed
    except ValueError:
        pass
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        try:
            parsed = json.loads(text[start : end + 1])
            if isinstance(parsed, dict):
                return parsed
        except ValueError:
            return {}
    return {}
