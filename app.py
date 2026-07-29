import os
import platform

import flask
from flask import Flask, jsonify

app = Flask(__name__)


@app.route("/")
def index():
    return f"""<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    <title>Hello World</title>
  </head>
  <body>
    <h1>Hello, World!</h1>
    <p>Flask {flask.__version__} on Python {platform.python_version()}</p>
  </body>
</html>
"""


@app.route("/health")
def health():
    return jsonify(
        status="ok",
        python=platform.python_version(),
        flask=flask.__version__,
    )


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 8000)))
