"""JSON API for Fate Reader.

Three concerns, all stateless: cast a chart from birth data (``/chart``), read the chart with the AI
(``/interpret`` for the six aspects, ``/dai-van`` for the periods), and answer questions about it
(``/chat``). The chart maths never needs the network, so ``/chart`` always works; the AI routes report
``enabled: false`` and a clean 503 when terra is unconfigured, per the platform degradation rule.

The client is the source of truth for the chart: it holds the ``birth`` object and posts it back on
every AI call, so the server keeps no per-user state and any worker can serve any request.
"""

from __future__ import annotations

from flask import jsonify, request

from . import llm, tuvi

_MIN_YEAR = 1900
_MAX_YEAR = 2100

# User-facing API messages in both supported languages. The client sends ``lang`` ("vi" default,
# "en" when the reader has switched the UI to English) so error text matches the interface.
_MSG = {
    "vi": {
        "no_chart": "Thiếu dữ liệu lá số.",
        "ai_off_read": "Luận giải AI chưa được cấu hình.",
        "ai_off_chat": "Đối thoại AI chưa được cấu hình.",
        "birth_nan": "Ngày, tháng, năm và giờ sinh phải là số.",
        "gender": "Giới tính phải là 'nam' hoặc 'nữ'.",
        "month": "Tháng sinh phải từ 1 đến 12.",
        "day": "Ngày sinh phải từ 1 đến 31.",
        "year": f"Năm sinh phải từ {_MIN_YEAR} đến {_MAX_YEAR}.",
        "hour": "Giờ sinh phải từ 0 đến 23.",
    },
    "en": {
        "no_chart": "Chart data is missing.",
        "ai_off_read": "AI interpretation is not configured.",
        "ai_off_chat": "AI dialogue is not configured.",
        "birth_nan": "Day, month, year and birth hour must be numbers.",
        "gender": "Gender must be 'male' or 'female'.",
        "month": "Birth month must be between 1 and 12.",
        "day": "Birth day must be between 1 and 31.",
        "year": f"Birth year must be between {_MIN_YEAR} and {_MAX_YEAR}.",
        "hour": "Birth hour must be between 0 and 23.",
    },
}


def _lang(data: dict) -> str:
    """The reader's chosen UI language, normalised to 'en' or (default) 'vi'."""
    return "en" if str((data or {}).get("lang", "")).strip().lower().startswith("en") else "vi"


def register_api(bp) -> None:
    @bp.route("/config", strict_slashes=False)
    def config():
        return jsonify(
            {
                "ai": llm.is_enabled(),
                "aspects": llm.aspects(),
            }
        )

    @bp.route("/api/chart", methods=["POST"])
    def chart():
        data = request.get_json(silent=True) or {}
        lang = _lang(data)
        birth, error = _read_birth(data, lang)
        if error:
            return jsonify({"error": "invalid_request", "message": error}), 400
        try:
            result = tuvi.build_chart(
                birth["day"], birth["month"], birth["year"], birth["hour"], birth["gender"]
            )
        except (ValueError, KeyError) as exc:
            return jsonify({"error": "invalid_request", "message": str(exc)}), 400
        return jsonify({"birth": birth, "chart": result.to_dict()})

    @bp.route("/api/interpret", methods=["POST"])
    def interpret():
        data = request.get_json(silent=True) or {}
        lang = _lang(data)
        chart = data.get("chart")
        if not isinstance(chart, dict):
            return jsonify({"error": "invalid_request", "message": _MSG[lang]["no_chart"]}), 400
        if not llm.is_enabled():
            return jsonify({"error": "unavailable", "message": _MSG[lang]["ai_off_read"]}), 503
        try:
            aspects = llm.interpret_aspects(chart, lang)
        except llm.LLMError as exc:
            return jsonify({"error": "llm", "message": str(exc)}), 502
        return jsonify({"aspects": aspects})

    @bp.route("/api/dai-van", methods=["POST"])
    def dai_van():
        data = request.get_json(silent=True) or {}
        lang = _lang(data)
        chart = data.get("chart")
        if not isinstance(chart, dict):
            return jsonify({"error": "invalid_request", "message": _MSG[lang]["no_chart"]}), 400
        if not llm.is_enabled():
            return jsonify({"error": "unavailable", "message": _MSG[lang]["ai_off_read"]}), 503
        try:
            text = llm.interpret_dai_van(chart, lang)
        except llm.LLMError as exc:
            return jsonify({"error": "llm", "message": str(exc)}), 502
        return jsonify({"text": text})

    @bp.route("/api/chat", methods=["POST"])
    def chat():
        data = request.get_json(silent=True) or {}
        lang = _lang(data)
        chart = data.get("chart")
        question = data.get("question")
        history = data.get("history") if isinstance(data.get("history"), list) else []
        if not isinstance(chart, dict):
            return jsonify({"error": "invalid_request", "message": _MSG[lang]["no_chart"]}), 400
        if not llm.is_enabled():
            return jsonify({"error": "unavailable", "message": _MSG[lang]["ai_off_chat"]}), 503
        try:
            answer = llm.answer_question(chart, question, history, lang)
        except llm.LLMError as exc:
            return jsonify({"error": "llm", "message": str(exc)}), 502
        return jsonify({"answer": answer})


def _read_birth(data: dict, lang: str = "vi") -> tuple[dict, str]:
    """Validate and normalise the posted birth data into ints + a gender string."""
    msg = _MSG.get(lang, _MSG["vi"])
    try:
        day = int(data.get("day"))
        month = int(data.get("month"))
        year = int(data.get("year"))
        hour = int(data.get("hour"))
    except (TypeError, ValueError):
        return {}, msg["birth_nan"]

    gender_raw = str(data.get("gender", "")).strip().lower()
    if gender_raw in ("nam", "male", "m", "trai"):
        gender = "nam"
    elif gender_raw in ("nữ", "nu", "female", "f", "gái"):
        gender = "nữ"
    else:
        return {}, msg["gender"]

    if not (1 <= month <= 12):
        return {}, msg["month"]
    if not (1 <= day <= 31):
        return {}, msg["day"]
    if not (_MIN_YEAR <= year <= _MAX_YEAR):
        return {}, msg["year"]
    if not (0 <= hour <= 23):
        return {}, msg["hour"]

    return {"day": day, "month": month, "year": year, "hour": hour, "gender": gender}, ""
