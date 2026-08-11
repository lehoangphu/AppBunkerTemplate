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
        birth, error = _read_birth(request.get_json(silent=True) or {})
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
        chart = data.get("chart")
        if not isinstance(chart, dict):
            return jsonify({"error": "invalid_request", "message": "Thiếu dữ liệu lá số."}), 400
        if not llm.is_enabled():
            return jsonify({"error": "unavailable", "message": "Luận giải AI chưa được cấu hình."}), 503
        try:
            aspects = llm.interpret_aspects(chart)
        except llm.LLMError as exc:
            return jsonify({"error": "llm", "message": str(exc)}), 502
        return jsonify({"aspects": aspects})

    @bp.route("/api/dai-van", methods=["POST"])
    def dai_van():
        data = request.get_json(silent=True) or {}
        chart = data.get("chart")
        if not isinstance(chart, dict):
            return jsonify({"error": "invalid_request", "message": "Thiếu dữ liệu lá số."}), 400
        if not llm.is_enabled():
            return jsonify({"error": "unavailable", "message": "Luận giải AI chưa được cấu hình."}), 503
        try:
            text = llm.interpret_dai_van(chart)
        except llm.LLMError as exc:
            return jsonify({"error": "llm", "message": str(exc)}), 502
        return jsonify({"text": text})

    @bp.route("/api/chat", methods=["POST"])
    def chat():
        data = request.get_json(silent=True) or {}
        chart = data.get("chart")
        question = data.get("question")
        history = data.get("history") if isinstance(data.get("history"), list) else []
        if not isinstance(chart, dict):
            return jsonify({"error": "invalid_request", "message": "Thiếu dữ liệu lá số."}), 400
        if not llm.is_enabled():
            return jsonify({"error": "unavailable", "message": "Đối thoại AI chưa được cấu hình."}), 503
        try:
            answer = llm.answer_question(chart, question, history)
        except llm.LLMError as exc:
            return jsonify({"error": "llm", "message": str(exc)}), 502
        return jsonify({"answer": answer})


def _read_birth(data: dict) -> tuple[dict, str]:
    """Validate and normalise the posted birth data into ints + a gender string."""
    try:
        day = int(data.get("day"))
        month = int(data.get("month"))
        year = int(data.get("year"))
        hour = int(data.get("hour"))
    except (TypeError, ValueError):
        return {}, "Ngày, tháng, năm và giờ sinh phải là số."

    gender_raw = str(data.get("gender", "")).strip().lower()
    if gender_raw in ("nam", "male", "m", "trai"):
        gender = "nam"
    elif gender_raw in ("nữ", "nu", "female", "f", "gái"):
        gender = "nữ"
    else:
        return {}, "Giới tính phải là 'nam' hoặc 'nữ'."

    if not (1 <= month <= 12):
        return {}, "Tháng sinh phải từ 1 đến 12."
    if not (1 <= day <= 31):
        return {}, "Ngày sinh phải từ 1 đến 31."
    if not (_MIN_YEAR <= year <= _MAX_YEAR):
        return {}, f"Năm sinh phải từ {_MIN_YEAR} đến {_MAX_YEAR}."
    if not (0 <= hour <= 23):
        return {}, "Giờ sinh phải từ 0 đến 23."

    return {"day": day, "month": month, "year": year, "hour": hour, "gender": gender}, ""
