"""Timer's JSON endpoints.

The countdown itself is entirely client-side — a chain of timers needs no server to tick — so the
server's only job is to store the chains people save and hand them back, either as **yours** (one
owner's, editable) or as **explore** (everyone's, read-only).

There are no built-in chains. Timer used to ship a code-level preset list, and the app now shows
only what people actually made: a starter set nobody wrote is not a library, and it drowned the
real chains in Explore. The consequence is deliberate and worth stating — with no database there is
nothing to browse, and the app is an editor and a runner, which both still work.

Two capabilities, each disabling only itself, following the platform rule:

* no database -> ``persists: false``. Saving, your list and Explore are unavailable; the editor and
  every timer still work, because they never touch the database.
* no sign-in  -> ``signIn: false``. There is nobody to attribute a saved chain to, so saving is
  closed. Explore still lists what others saved, because reading it needs no identity.
* no Speech   -> ``voice: false``. The page speaks with the browser's own voice instead of Azure's,
  which is exactly how the app sounded before :mod:`voice` existed.

``get_engine()`` raises ``RuntimeError`` when no connection string is configured, which is an
ordinary state rather than a bug, so it is caught alongside the SQLAlchemy errors — a narrower
except would turn "no database" into a 500 HTML page for a JSON client.
"""

from __future__ import annotations

import json

from flask import current_app, jsonify, request
from sqlalchemy.exc import SQLAlchemyError

import auth
import db

from . import diagnostics, share, store, translate, voice

STORE_ERRORS = (SQLAlchemyError, OSError, RuntimeError)


def _error(code: str, message: str, status: int):
    return jsonify(error=code, message=message), status


def _owner() -> str:
    """The signed-in address, normalised, or ``""`` when nobody is signed in."""
    user = auth.current_user() or {}
    email = user.get("email", "")
    if not isinstance(email, str):
        return ""
    return email.strip().lower()[:320]


def _can_persist() -> bool:
    return db.is_configured()


def register_api(bp) -> None:
    @bp.route("/api/intro-diagnostics", methods=["POST"])
    def intro_diagnostics():
        """Accept one bounded, content-free event from an installed app's introduction handoff."""
        if request.content_length is not None and request.content_length > 4096:
            return _error("invalid_request", "Diagnostic event is too large.", 400)
        if not request.is_json:
            return _error("invalid_request", "Diagnostic event is invalid.", 400)
        raw = request.stream.read(4097)
        if len(raw) > 4096:
            return _error("invalid_request", "Diagnostic event is too large.", 400)
        try:
            payload = json.loads(raw)
        except (UnicodeDecodeError, json.JSONDecodeError):
            return _error("invalid_request", "Diagnostic event is invalid.", 400)
        if not diagnostics.record(payload):
            return _error("invalid_request", "Diagnostic event is invalid.", 400)
        return "", 204

    @bp.route("/config")
    def config():
        """Non-secret bootstrap: which capabilities are live, and the editor's ceilings."""
        owner = _owner()
        return jsonify(
            persists=_can_persist(),
            signIn=auth.is_configured(),
            signedIn=bool(owner),
            maxSteps=store.MAX_STEPS,
            maxSeconds=store.MAX_SECONDS,
            # `null` on purpose, and it is a statement rather than a gap: the two introductions have
            # **no editing ceiling**. They used to report 2000 and 500, which is what the page turned
            # into a `maxlength` that stopped the keyboard mid-sentence. `maxTextAbsolute` is the one
            # bound left — a safety valve the server *refuses* past, never trims to.
            maxIntro=None,
            maxStepIntro=None,
            maxTextAbsolute=store.MAX_TEXT_ABSOLUTE,
            # The closing words. `closingPhrases` are the ids a chain saved by the older page may
            # carry — the editor is one text box now and never sends them, but the list stays because
            # the server still *accepts* them, and a client that has to render one needs to know
            # which ids this deployment has wording for. `maxClosingText` is what the box may hold.
            closingPhrases=list(store.CLOSING_PHRASES),
            maxClosingParts=store.MAX_CLOSING_PARTS,
            maxClosingText=store.MAX_CLOSING_TEXT,
            # The spoken voice. `voice` false means the page keeps its own Web Speech voice, which
            # is exactly how the app behaved before Azure was wired in.
            voice=voice.is_enabled(),
            voiceMaxChars=voice.MAX_CHARS,
            voiceResources=voice.resources_status(),
            voiceOptions=voice.voice_options(),
            voiceDefaults={lang: voice.voice_for(lang) for lang in voice.LOCALES},
            translation=translate.is_enabled(),
            # The reading-speed steps the +/− control moves through, and what each one is shown as.
            # Published rather than hard-coded in the client for the reason every other ceiling here
            # is: the server is what actually honours them, so a client that invented its own would
            # ask for a pace this deployment silently rounds back to the default.
            readingSpeeds=[{"step": step, "factor": factor}
                           for step, factor in sorted(voice.SPEEDS.items())],
            defaultReadingSpeed=voice.DEFAULT_SPEED,
        )

    @bp.route("/api/translate-intro", methods=["POST"])
    @bp.route("/api/translate", methods=["POST"])
    def translate_intro():
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return _error("invalid_request", "A JSON object is required.", 400)
        text = store.clean_intro(data.get("text"))
        source = data.get("source")
        target = data.get("target")
        if not text or not isinstance(source, str) or not isinstance(target, str):
            return _error("invalid_request", "Text, source, and target are required.", 400)
        if store.over_absolute_limit(text):
            return _error("invalid_request", "The text is too long to translate.", 400)
        try:
            result = translate.translate(text, source, target)
        except ValueError as exc:
            return _error("invalid_request", str(exc), 400)
        except (RuntimeError, OSError, translate.llm.LLMError):
            return _error("unavailable", "Translation is unavailable right now.", 503)
        return jsonify(text=result, source=source, target=target)

    @bp.route("/api/tts")
    def tts():
        """One spoken line as MP3, in the interface language and selected voice.

        A `GET` with the text in the query on purpose: the browser's own HTTP cache then replays a
        repeated announcement with no request at all, which is what makes the second run of a chain
        speak instantly. `text` is capped and the language and style are validated against fixed
        sets, so nothing a caller sends reaches the upstream API unchecked. ``voice`` is checked
        against :mod:`timer.voice`'s allowlist and otherwise falls back to the configured default.
        """
        text = (request.args.get("text") or "").strip()
        if not text:
            return _error("invalid_request", "Say what?", 400)
        if len(text) > voice.MAX_CHARS:
            return _error("invalid_request", "That is longer than one spoken line.", 400)
        if not voice.is_enabled():
            # Not an error the page should show: it simply falls back to the device's own voice.
            return _error("unavailable", "Speech is not configured.", 503)
        try:
            audio = voice.say(text, request.args.get("lang"), request.args.get("style"),
                              request.args.get("speed"), request.args.get("voice"))
        except voice.VoiceError as exc:
            return _error("speech_failed", str(exc), 502)
        response = current_app.response_class(audio, mimetype=voice.AUDIO_MIME)
        # `private`, not `public`: the audio depends on TIMER_VOICE_*, which is not in the URL, so a
        # shared cache keyed on the URL alone would keep serving the old voice for a week after an
        # operator changed it. The listener's own browser is the cache that matters anyway.
        response.headers["Cache-Control"] = "private, max-age=604800"
        return response

    @bp.route("/api/chains")
    def list_chains():
        """The signed-in user's saved chains, newest first, plus the ones they have starred.

        A signed-out visitor gets an empty list rather than a 401: having nothing saved and not
        being able to save are the same empty state to the page, and it is not an error to look.

        Both lists come back in **one** answer because Yours draws them as one screen — the user's
        own chains, then their favourites underneath. Two endpoints would mean two round trips and a
        window in which the page had one half of a screen and not the other.
        """
        owner = _owner()
        if not owner or not _can_persist():
            return jsonify(chains=[], favourites=[], canSave=bool(owner) and _can_persist())
        try:
            return jsonify(
                chains=store.list_chains(owner),
                favourites=store.list_favourite_chains(owner),
                canSave=True,
            )
        except STORE_ERRORS:
            return _error("unavailable", "Saved chains are unavailable right now.", 503)

    @bp.route("/api/chains/explore")
    def explore_chains():
        """Every chain anyone has saved — the Explore section.

        Deliberately open to signed-out visitors: Explore is the app's only browsable content now
        that the built-in chains are gone, and requiring an account to *look* would leave a first
        visit with an empty screen. Editing is what needs an identity, and that is enforced on the
        write endpoints rather than here.

        ``?sort=latest|popular`` picks the order, defaulting to ``latest``. An unrecognised value
        falls back to the default rather than erroring, and the answer always names the sort it
        actually used, so the client can never draw a control that disagrees with the list under it.
        """
        sort = store.clean_sort(request.args.get("sort"))
        if not _can_persist():
            return jsonify(chains=[], sort=sort)
        try:
            return jsonify(chains=store.list_public_chains(_owner(), sort), sort=sort)
        except STORE_ERRORS:
            return _error("unavailable", "Chains are unavailable right now.", 503)

    @bp.route("/api/chains/<chain_id>")
    def get_chain(chain_id):
        """One chain by id — what a shared link resolves.

        Open to signed-out visitors for the same reason Explore is: a link is handed to somebody who
        does not own the chain and usually is not signed in, so requiring an identity would make
        every share fail for exactly the people it was sent to. The answer carries ``mine``, which is
        what the page reads to decide whether the editor opens editable or read-only — and that is a
        hint for drawing, never a permission: every write endpoint still carries the owner in its
        own WHERE clause.
        """
        if not _can_persist():
            return _error("unavailable", "Chains are unavailable right now.", 503)
        try:
            chain = store.get_chain(chain_id, _owner())
        except STORE_ERRORS:
            return _error("unavailable", "Chains are unavailable right now.", 503)
        if chain is None:
            return _error("not_found", "No such chain.", 404)
        return jsonify(chain=chain)

    @bp.route("/api/chains/<chain_id>/share")
    def share_chain(chain_id):
        """The link to this chain, and that same link as a QR code.

        One answer carries both because they are one thing shown two ways — the picture people scan
        and the text they copy. Building the link in the browser from ``location.origin`` would work
        and is still wrong: the QR would then be generated from one string and the copy button would
        offer another, and nothing would ever tell you they had drifted.

        The chain is looked up first, so a card for a chain somebody has since deleted answers 404
        instead of handing out a link that opens nothing.
        """
        if not _can_persist():
            return _error("unavailable", "Chains are unavailable right now.", 503)
        try:
            chain = store.get_chain(chain_id)
        except STORE_ERRORS:
            return _error("unavailable", "Chains are unavailable right now.", 503)
        if chain is None:
            return _error("not_found", "No such chain.", 404)
        url = share.share_url(chain_id)
        return jsonify(chainId=chain_id, name=chain["name"], url=url, qr=share.qr_data_uri(url))

    @bp.route("/api/chains/<chain_id>/load", methods=["POST"])
    def load_chain(chain_id):
        """Count one load of a chain from Explore — the whole of what "popular" means here.

        No sign-in required, for the same reason Explore itself needs none: the people this
        ordering is for are the ones browsing, and half of them are signed out. Nothing is
        attributed to anybody, so there is nothing an identity would protect.

        A store failure is deliberately **not** an error the page has to handle: the chain is
        already open in the editor by the time this is called, so answering 503 would turn a missed
        tally into a red message about something that plainly worked. It answers
        ``counted: false`` instead, and the ordering is one load out of date.
        """
        if not _can_persist():
            return jsonify(loads=None, counted=False)
        try:
            loads = store.record_load(chain_id)
        except STORE_ERRORS:
            return jsonify(loads=None, counted=False)
        if loads is None:
            return _error("not_found", "No such chain.", 404)
        return jsonify(loads=loads, counted=True)

    @bp.route("/api/chains/<chain_id>/favourite", methods=["POST", "DELETE"])
    def favourite_chain(chain_id):
        """Star or un-star one chain, for the signed-in reader.

        A favourite belongs to the **reader**, not to the chain, which is why this needs an identity
        where :func:`load_chain` next door deliberately does not: a load is an anonymous tally, a
        star is a list somebody owns and will come back to.

        Both verbs answer the same shape — ``{chainId, starred}`` — so the page can set the button's
        state from the reply rather than from what it hoped would happen. It never has to infer the
        outcome from which method it sent.

        ``POST`` is idempotent (see :func:`store.add_favourite`), and ``DELETE`` deliberately answers
        ``200`` even when there was nothing to remove: the page asks the user to confirm before
        calling it, and 404-ing somebody who has just confirmed they want the star gone would be the
        app arguing with an outcome it already agrees with. **A chain that does not exist is still a
        404 on POST**, because that is a card the browser is showing for something that has since
        been deleted, and silently storing a star for it would put a dead card in their list.
        """
        owner = _owner()
        if not owner:
            return _error("forbidden", "Sign in to keep favourites.", 403)
        if not _can_persist():
            return _error("unavailable", "Favourites are unavailable right now.", 503)

        if request.method == "DELETE":
            try:
                store.remove_favourite(owner, chain_id)
            except STORE_ERRORS:
                return _error("unavailable", "Favourites are unavailable right now.", 503)
            return jsonify(chainId=chain_id, starred=False)

        try:
            added = store.add_favourite(owner, chain_id)
        except STORE_ERRORS:
            return _error("unavailable", "Favourites are unavailable right now.", 503)
        if added is None:
            return _error("not_found", "No such chain.", 404)
        return jsonify(chainId=chain_id, starred=True)

    @bp.route("/api/chains", methods=["POST"])
    def create_chain():
        owner = _owner()
        if not owner:
            return _error("forbidden", "Sign in to save a chain.", 403)
        if not _can_persist():
            return _error("unavailable", "Saved chains are unavailable right now.", 503)

        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return _error("invalid_request", "A JSON object is required.", 400)

        name = (data.get("name") or "").strip()[: store.MAX_NAME] if isinstance(data.get("name"), str) else ""
        if not name:
            return _error("invalid_request", "A non-empty 'name' is required.", 400)
        purpose = (data.get("purpose") or "").strip()[: store.MAX_NAME] if isinstance(data.get("purpose"), str) else ""
        # The spoken introduction is optional: a chain with nothing to say simply starts.
        intro = store.clean_intro(data.get("intro"))
        intro_translations = data.get("introTranslations")
        language = store.clean_language(data.get("language"))
        # The closing words are optional too, and their *absence* is not the same as an empty list:
        # a client that predates them gets the line the app always showed, while a client that sends
        # `[]` has been told to say nothing at the end. `clean_closing` draws that distinction.
        closing = store.clean_closing(data.get("closing"))
        # The pace this chain starts its readings at. Absent means the app's own, which is what
        # every chain saved before this existed carries.
        intro_speed = store.clean_speed(data.get("introSpeed"))
        steps = store.clean_steps(data.get("steps"))
        if not steps:
            return _error("invalid_request", "At least one step with a positive duration is required.", 400)

        # Introductions are no longer shortened to fit (see `store.MAX_TEXT_ABSOLUTE`). The one
        # bound left is a safety valve, and it is checked *after* cleaning and answered with a 400
        # naming the field. Refusing is the point: this route used to accept an over-long
        # introduction and store a trimmed one, so the save reported success and the words were
        # gone. A person who has just written three thousand words is owed an error, not a surprise.
        if store.over_absolute_limit(intro):
            return _error(
                "invalid_request",
                f"The introduction is longer than {store.MAX_TEXT_ABSOLUTE} characters.",
                400,
            )
        for index, step in enumerate(steps, start=1):
            if store.over_absolute_limit(step["intro"]):
                return _error(
                    "invalid_request",
                    f"Timer {index}'s introduction is longer than "
                    f"{store.MAX_TEXT_ABSOLUTE} characters.",
                    400,
                )

        try:
            chain = store.save_chain(
                owner=owner,
                name=name,
                purpose=purpose,
                steps=steps,
                intro=intro,
                closing=closing,
                intro_speed=intro_speed,
                intro_translations=intro_translations,
                language=language,
            )
        except STORE_ERRORS:
            return _error("unavailable", "The chain could not be saved right now.", 503)
        return jsonify(chain=chain), 201

    @bp.route("/api/chains/<chain_id>", methods=["DELETE"])
    def remove_chain(chain_id):
        owner = _owner()
        if not owner:
            return _error("forbidden", "Sign in to delete a chain.", 403)
        if not _can_persist():
            return _error("unavailable", "Saved chains are unavailable right now.", 503)
        try:
            deleted = store.delete_chain(owner, chain_id)
        except STORE_ERRORS:
            return _error("unavailable", "The chain could not be deleted right now.", 503)
        if not deleted:
            return _error("not_found", "No such chain.", 404)
        return jsonify(deleted=chain_id)
