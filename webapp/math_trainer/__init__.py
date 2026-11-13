"""Photo-powered math skill builder and practice API."""
from __future__ import annotations

import base64
import json
import logging
import os
import re

import requests
from flask import Blueprint, jsonify, render_template, request

bp = Blueprint("math_trainer", __name__, url_prefix="/math_trainer", template_folder="templates", static_folder="static")
log = logging.getLogger(__name__)
MAX_IMAGE_BYTES = 8 * 1024 * 1024


def _provider():
    keys = ("AZURE_OPENAI_LUNA_ENDPOINT", "AZURE_OPENAI_LUNA_KEY", "AZURE_OPENAI_LUNA_DEPLOYMENT")
    if all(os.environ.get(k) for k in keys):
        return tuple(os.environ[k] for k in keys)
    return None


@bp.route("/", strict_slashes=False)
def index():
    return render_template("math_trainer/index.html")


@bp.get("/config")
def config():
    return jsonify({"enabled": True, "imageSkillGeneration": bool(_provider()), "maxImageBytes": MAX_IMAGE_BYTES})


@bp.post("/api/skills/generate")
def generate_skill():
    provider = _provider()
    if not provider:
        return jsonify(error="Photo-to-skill AI is unavailable. You can still make a skill by hand."), 503
    upload = request.files.get("image")
    if upload is None or not upload.filename:
        return jsonify(error="Choose a photo first."), 400
    raw = upload.stream.read(MAX_IMAGE_BYTES + 1)
    if len(raw) > MAX_IMAGE_BYTES:
        return jsonify(error="That photo is too large. Choose one under 8 MB."), 413
    if not upload.mimetype or not upload.mimetype.startswith("image/"):
        return jsonify(error="Please choose an image file."), 415
    endpoint, key, deployment = provider
    prompt = ("You are a friendly elementary math tutor. Read the math problem from this image. "
              "Return only JSON with keys name (short funny appealing skill name for an 8-year-old), "
              "concept (one sentence), and questions (array of exactly 5 objects, each with prompt, "
              "answer, explanation). Make new analogous problems, not copies. Answers should be concise.")
    data_url = f"data:{upload.mimetype};base64,{base64.b64encode(raw).decode('ascii')}"
    body = {"model": deployment, "input": [{"role": "user", "content": [
        {"type": "input_text", "text": prompt}, {"type": "input_image", "image_url": data_url}
    ]}]}
    try:
        response = requests.post(endpoint, headers={"api-key": key, "Content-Type": "application/json"}, json=body, timeout=45)
        response.raise_for_status()
        result = response.json()
        text = "".join(part.get("text", "") for item in result.get("output", [])
                       for part in item.get("content", []) if part.get("type") == "output_text")
        parsed = json.loads(re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip(), flags=re.I))
        if not isinstance(parsed.get("questions"), list) or len(parsed["questions"]) != 5:
            raise ValueError("The tutor did not return five practice questions")
        parsed["questions"] = [{"prompt": str(q["prompt"])[:500], "answer": str(q["answer"])[:100],
                                "explanation": str(q.get("explanation", "Try breaking it into smaller steps."))[:500]}
                               for q in parsed["questions"]]
        parsed["name"] = str(parsed.get("name", "Number Noodle Quest"))[:70]
        parsed["concept"] = str(parsed.get("concept", "Math practice"))[:240]
        return jsonify(parsed)
    except (requests.RequestException, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        log.warning("Math Trainer skill generation failed: %s", exc)
        return jsonify(error="The photo tutor had a hiccup. Try again or create this skill by hand."), 502
