import os
import platform

import flask
from flask import Flask, jsonify, render_template

from registry import SUB_APPS

app = Flask(__name__)


@app.route("/")
def index():
    return render_template(
        "index.html",
        apps=SUB_APPS,
        python_version=platform.python_version(),
        flask_version=flask.__version__,
    )


@app.route("/health")
def health():
    return jsonify(
        status="ok",
        python=platform.python_version(),
        flask=flask.__version__,
        apps=len(SUB_APPS),
    )


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 8000)))
