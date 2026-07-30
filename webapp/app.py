import os
import platform

import flask
from dotenv import load_dotenv
from flask import Flask, jsonify, render_template

import db
from registry import SUB_APPS
from translator import bp as translator_bp

load_dotenv()

app = Flask(__name__)

# The translator's PCM endpoints read the request body into memory, so cap it before Werkzeug
# allocates anything. Comfortably above realtime.MAX_AUDIO_BYTES (30s of 24 kHz mono PCM) while
# still bounding what an unauthenticated caller can make a worker allocate. Over this, Flask
# returns 413 instead of the process growing until App Service kills the container.
app.config["MAX_CONTENT_LENGTH"] = 4 * 1024 * 1024

app.register_blueprint(translator_bp)


@app.context_processor
def inject_runtime():
    return {
        "python_version": platform.python_version(),
        "flask_version": flask.__version__,
    }


@app.route("/")
def index():
    return render_template("index.html", apps=SUB_APPS)


@app.route("/health")
def health():
    return jsonify(
        status="ok",
        python=platform.python_version(),
        flask=flask.__version__,
        apps=len(SUB_APPS),
        database="configured" if db.is_configured() else "not configured",
    )


@app.route("/health/db")
def health_db():
    result = db.check_connection()
    return jsonify(result), 200 if result["status"] == "ok" else 503


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 8000)))
