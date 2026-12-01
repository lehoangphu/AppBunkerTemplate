"""Revalidate documents and use content-addressed URLs for rendered static assets."""
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
from flask import request
from werkzeug.security import safe_join


@lru_cache(maxsize=2048)
def _version(path):
    return sha256(Path(path).read_bytes()).hexdigest()[:16]


def init_app(app):
    @app.url_defaults
    def version_asset(endpoint, values):
        if endpoint != "static" and not endpoint.endswith(".static"):
            return
        owner = app if endpoint == "static" else app.blueprints.get(endpoint.rsplit(".", 1)[0])
        folder = getattr(owner, "static_folder", None)
        filename = values.get("filename")
        path = safe_join(folder, filename) if folder and isinstance(filename, str) else None
        if path and Path(path).is_file():
            values["rev"] = _version(path)

    @app.after_request
    def revalidate(response):
        endpoint = request.endpoint or ""
        if request.path == "/static/release.json":
            response.headers["Cache-Control"] = "no-store"
        elif response.mimetype == "text/html" or endpoint == "static" or endpoint.endswith(".static"):
            # Keep stronger existing privacy requirements on authenticated app responses.
            if not response.cache_control.no_store:
                response.headers["Cache-Control"] = ("private, no-cache" if response.mimetype == "text/html" else "no-cache")
        return response
