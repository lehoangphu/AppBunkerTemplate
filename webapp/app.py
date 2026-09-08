import json
import os
import platform

import flask
from dotenv import load_dotenv
from flask import Flask, abort, jsonify, render_template, request
from flask_sock import Sock

import admins
import auth
import catalog
import db
import pwa
import robots
import scenarios
from feedback import init_app as init_feedback
from admin import bp as admin_bp
from anle import bp as anle_bp
from bookreader import bp as bookreader_bp
from bookreader.stream import register_stream as register_bookreader_stream
from fate_reader import bp as fate_reader_bp
from legalrally import bp as legalrally_bp
from masterbuilder import bp as masterbuilder_bp
from meetingapp import bp as meetingapp_bp
from memorial import bp as memorial_bp
from prank_sound import bp as prank_sound_bp
from secondbrain import bp as secondbrain_bp
from secondbrain.stream import register_stream as register_secondbrain_stream
from vy_email_system import bp as vy_email_system_bp
from registry import SUB_APPS
from timer import bp as timer_bp
from translatordemo import bp as translatordemo_bp
from translatordemo.room import register_room as register_translatordemo_room
from translatordemo.stream import register_stream as register_translatordemo_stream
from vietnamese import bp as vietnamese_bp
from vietnamese.room import register_room as register_vietnamese_room
from vietnamese.stream import register_stream as register_vietnamese_stream
from voiceassistant import bp as voiceassistant_bp
from voiceassistant.stream import register_stream as register_voiceassistant_stream

load_dotenv()

app = Flask(__name__)

# Two different callers push against this cap. The realtime PCM endpoints read the request body into
# memory, so it must sit comfortably above realtime.MAX_AUDIO_BYTES (30s of 24 kHz mono PCM); the
# Book Reader's upload must fit a real EPUB or PDF, which 4 MB does not. Over the limit Flask
# returns 413 instead of the process growing until App Service kills the container.
app.config["MAX_CONTENT_LENGTH"] = 32 * 1024 * 1024

# Platform-wide Google sign-in. One signed session cookie set at "/" is sent to every app on this
# origin, so a user logs in once and stays logged in across all apps. Disables itself cleanly when
# GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET are unset. See webapp/auth.py.
auth.init_app(app)

# The platform admin role, and the ``is_platform_admin`` flag every template can read. Sits next to
# auth because it answers a question only sign-in can answer; the console's own routes re-check it
# server-side. See webapp/admins.py.
admins.init_app(app)

# Site-wide crawler policy: noindex on every response, a robots.txt that names the AI-training
# tokens, and a 403 for user agents that identify as scrapers. Registered before the blueprints so
# its before_request gate runs ahead of any app's own. See webapp/robots.py.
robots.init_app(app)

app.register_blueprint(translatordemo_bp)
app.register_blueprint(vietnamese_bp)
app.register_blueprint(voiceassistant_bp)
app.register_blueprint(bookreader_bp)
app.register_blueprint(legalrally_bp)
app.register_blueprint(meetingapp_bp)
app.register_blueprint(masterbuilder_bp)
app.register_blueprint(anle_bp)
app.register_blueprint(fate_reader_bp)
app.register_blueprint(timer_bp)
app.register_blueprint(memorial_bp)
app.register_blueprint(prank_sound_bp)
app.register_blueprint(secondbrain_bp)
app.register_blueprint(vy_email_system_bp)

# The admin console. Deliberately not a registry app: it must not appear on the launcher, must not
# be framed, and must not count itself as an app open. See webapp/admin/__init__.py.
app.register_blueprint(admin_bp)

# Platform-wide signed-in feedback. The blueprint owns its lazy feedback_ tables and private media
# routes; the shared shell renders the widget on every Flask page without app-specific wiring.
init_feedback(app)

# Per-app scenario telemetry. Declared centrally in webapp/scenarios.py and recorded by an
# after_request hook, so no app imports telemetry and no app's behaviour can change because of it —
# the same arrangement as _track_app_open below. Registered after the blueprints so every route it
# names already exists.
scenarios.init_app(app)

# WebSocket support: the VoiceAssistant's full-duplex voice bridge, the translators' simultaneous
# face-to-face mode and their live meeting rooms, and the Book Reader's discussion mode. flask-sock
# rides the existing gunicorn threads (the App Service startup command runs --threads), so no
# separate server is needed; WebSockets must also be enabled on the App Service itself for the
# upgrade to survive in production.
#
# A meeting room lives in the memory of whichever process serves it, so the startup command runs a
# *single* worker. Raising --workers would split rooms across processes and neither half would hear
# the other. See AGENTS.md.
sock = Sock(app)
register_voiceassistant_stream(sock, "/voiceassistant/stream")
register_translatordemo_stream(sock, "/translatordemo/gpt/stream")
register_vietnamese_stream(sock, "/vietnamese/gpt/stream")
register_translatordemo_room(sock, "/translatordemo/gpt/room")
register_vietnamese_room(sock, "/vietnamese/gpt/room")
register_bookreader_stream(sock, "/bookreader/stream")
register_secondbrain_stream(sock)

# The root page of each registered app, keyed by slug. Serving any of these counts as one "open",
# which powers the home page's "Most used" ordering. Built once from the registry.
_APP_PATHS = {catalog.slug_for(item.url): item.url.rstrip("/") for item in SUB_APPS}


@app.context_processor
def inject_pwa():
    """Give every rendered page the PWA identity for the app it belongs to.

    The current app is inferred from the request path, so an app page gets its own manifest, icon
    and theme colour while the launcher (and anything else) gets the site-wide "Prototype" identity.
    """
    return {"pwa": pwa.pwa_context(request.path)}


def _manifest_response(data):
    return app.response_class(
        json.dumps(data, ensure_ascii=False),
        mimetype="application/manifest+json",
    )


@app.route("/manifest.webmanifest")
def site_manifest():
    """The launcher's site-wide installable manifest (scope ``/``)."""
    return _manifest_response(pwa.manifest_for(None))


@app.route("/<slug>/manifest.webmanifest")
def app_manifest(slug):
    """A single app's installable manifest (scope ``/<slug>/``). 404 for an unknown slug."""
    data = pwa.manifest_for(slug)
    if data is None:
        abort(404)
    return _manifest_response(data)


@app.route("/sw.js")
def service_worker():
    """Serve the one root-scoped service worker.

    Static files default to a ``/static/`` scope, so the worker is served from the root path with
    ``Service-Worker-Allowed: /`` to let it control every app and the launcher. ``no-cache`` keeps
    the browser checking for a new worker on each load.
    """
    response = app.send_static_file("sw.js")
    response.headers["Service-Worker-Allowed"] = "/"
    response.headers["Cache-Control"] = "no-cache"
    response.headers["Content-Type"] = "application/javascript"
    return response


@app.after_request
def _track_app_open(response):
    """Record a page view whenever an app's root page is served (direct load or launcher iframe).

    Kept here, not in each app, so apps stay unaware of tracking. Only successful HTML GETs of an
    app's own root path count — sub-routes, assets, health checks and errors do not.
    """
    if request.method == "GET" and response.status_code == 200:
        path = request.path.rstrip("/") or "/"
        for slug, root in _APP_PATHS.items():
            if path == root:
                catalog.record_open(slug)
                break
    return response


@app.route("/")
def index():
    return render_template("index.html", apps=catalog.list_apps(SUB_APPS))


@app.route("/privacy")
def privacy():
    return render_template("privacy.html")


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
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 8000)), threaded=True)
