"""Endpoints for the Book Reader.

Four capabilities, four failure modes, and each one disables only itself:

* no database  -> ``persists: false``; the library and upload are unavailable, the page still loads
* no Speech    -> ``narration: false``; books still upload and can be read on screen
* no realtime  -> ``discussion: false``; narration is unaffected
* no sign-in   -> ``signIn: false``; ownership cannot be established, so every book is everyone's
  and the app behaves exactly as it did before visibility existed

Narration audio is returned as ``audio/mpeg`` bytes rather than base64 JSON, so the browser can hand
the URL straight to an ``<audio>`` element and let it stream and buffer. Discussion audio *is* base64
inside JSON, because that response also carries the transcript and reply text.

Every route that can expose a book's *content* — its metadata, its text, its narration audio and the
discussion grounded in it — resolves the book through :func:`store.get_book` with the caller's
access, which returns ``None`` for a private book that is not theirs. A missed check therefore fails
closed, and a private book answers 404 exactly like one that does not exist.
"""

from __future__ import annotations

import base64

from flask import Response, jsonify, request
from sqlalchemy.exc import SQLAlchemyError
from werkzeug.exceptions import RequestEntityTooLarge

import auth
import db

from . import blocks as blocking
from . import access, extract, language, realtime, share, store, tts
from .schema import VISIBILITIES

# get_engine() raises RuntimeError when no connection string is set, which is an ordinary state.
STORE_ERRORS = (SQLAlchemyError, OSError, RuntimeError)

# A book longer than this is truncated at upload. Well past any normal novel, and a bound on how
# much one upload can cost in storage and synthesis.
MAX_BOOK_CHARS = 4_000_000

# Narration audio is immutable for a given (book, block, voice) — a block's text never changes once
# written. A long cache lifetime therefore costs nothing and keeps replays off the network. A private
# book's audio is marked `private` so only the listener's own browser may store it: `public` would
# let a shared proxy or CDN keep it and hand it to somebody else.
AUDIO_CACHE_CONTROL = "public, max-age=604800"
AUDIO_CACHE_CONTROL_PRIVATE = "private, max-age=604800"


def _audio_cache_control(book: dict) -> str:
    return (
        AUDIO_CACHE_CONTROL
        if (book or {}).get("visibility") == store.PUBLIC
        else AUDIO_CACHE_CONTROL_PRIVATE
    )


def _voice_for(book: dict, requested) -> str:
    """The voice to narrate this book with.

    ``tts.clean_voice`` only asks whether a voice exists, which is not the same question. Every
    Vietnamese voice exists, and a native Vietnamese voice reading English is measured at 19%
    recognisable — gibberish. So the request is checked against the voices this *book* offers, not
    against the global list, and anything else falls back to the book's own default rather than to
    the app-wide English one. That covers a client that forgot the parameter, a voice remembered
    from the previous book, and a hand-written URL alike; the server is correct on its own and the
    query parameter is only ever an override within what the book allows.
    """
    candidate = (requested or "").strip()
    language = (book or {}).get("language") or ""
    if candidate and any(voice["id"] == candidate for voice in tts.voices_for(language)):
        return candidate
    return tts.default_voice_for(language)


def _decode_audio(value) -> bytes:
    if not isinstance(value, str) or not value:
        return b""
    try:
        return base64.b64decode(value, validate=False)
    except (ValueError, TypeError):
        return b""


def _int_arg(source, name: str, default: int) -> int:
    try:
        return int(source.get(name, default))
    except (TypeError, ValueError):
        return default


def _body() -> dict:
    """The request's JSON object, or an empty dict.

    ``get_json(silent=True) or {}`` is not enough on its own: a JSON array, string or number parses
    fine and is truthy, so the next ``.get()`` would raise AttributeError and hand a JSON client a
    500 HTML page.
    """
    payload = request.get_json(silent=True)
    return payload if isinstance(payload, dict) else {}


def _viewer() -> str:
    """The signed-in address that owns and reads books, or ``""`` when nobody is signed in."""
    return access.viewer_email()


def _access() -> dict:
    """The caller's access, as keyword arguments for the store's read helpers."""
    return access.of()


def _fraction_read(idx: int, total: int) -> float:
    """How far through a book a saved position is, as 0..1.

    ``(idx + 1) / total`` rather than ``idx / total``, so that stopping on the last passage counts
    as finishing the book rather than as one passage short of it. Nothing records whether the last
    passage was *played* to the end or merely reached, and the difference between the two readings
    is a single passage, so the generous one is the useful one.
    """
    if total <= 0:
        return 0.0
    return max(0.0, min(1.0, (idx + 1) / total))


def _percent_read(idx: int, total: int) -> int:
    """The whole-number percentage a library card shows.

    Never rounds *up* to 100: on a long book the last several passages all round to 100, and "100%"
    on a card that carries no passage count beside it reads as "finished". Only a position that
    genuinely is at the end reports 100.
    """
    fraction = _fraction_read(idx, total)
    whole = round(fraction * 100)
    if whole >= 100 and fraction < 1:
        return 99
    return max(0, min(100, whole))


def _position_phrase(idx: int, total: int) -> str:
    """A human phrase for where the listener is, for the discussion prompt."""
    if total <= 1:
        return ""
    percent = round(_fraction_read(idx, total) * 100)
    return f"about {max(1, min(99, percent))}%"


def _stamp_progress(shelves: dict, listener_id: str) -> None:
    """Add ``blockIdx`` and ``percent`` to every listed book this listener has started.

    One query covers both shelves, so a library of any size still costs a single round trip.

    A book with no saved position is left without either key rather than given a zero. The page
    draws a bar only for books that carry them, so "never opened" shows nothing at all while
    "opened, still at the beginning" shows an empty bar — a distinction a defaulted ``0`` would
    destroy.

    Failure is swallowed on purpose. A progress bar is an embellishment on top of the library, and
    losing the embellishment must never cost somebody the library itself.
    """
    if not listener_id:
        return
    listed = [book for shelf in shelves.values() for book in shelf]
    if not listed:
        return

    try:
        saved = store.progress_for(
            listener_id=listener_id, book_ids=[book["id"] for book in listed]
        )
    except STORE_ERRORS:
        return

    for book in listed:
        idx = saved.get(book["id"])
        if idx is None:
            continue
        book["blockIdx"] = idx
        book["percent"] = _percent_read(idx, book.get("blockCount") or 0)


def _trim_sections(sections: list[dict], budget: int) -> list[dict]:
    """Cut sections off at the same character budget the whole-book text was cut at.

    ``MAX_BOOK_CHARS`` truncates the book, so the sections have to be truncated to match — otherwise
    a chapter list would promise chapters whose text was never stored.
    """
    out: list[dict] = []
    for section in sections:
        text = section.get("text") or ""
        if budget <= 0:
            break
        if len(text) > budget:
            text = text[:budget]
        out.append({"title": section.get("title") or "", "text": text})
        budget -= len(text)
    return out


def register_api(bp) -> None:
    @bp.app_errorhandler(RequestEntityTooLarge)
    def too_large(exc):
        """Keep 413 as JSON — both upload and discussion callers parse JSON."""
        return jsonify(error="That file was too large. The limit is 32 MB."), 413

    @bp.route("/config")
    def config():
        """Non-secret bootstrap. The page uses these flags to explain what is unavailable."""
        viewer = _viewer()
        return jsonify(
            narration=tts.is_enabled(),
            narrationResources=tts.resources_status(),
            discussion=realtime.is_enabled(),
            # Which realtime resources back discussion and whether each is answering — the same
            # reasoning as narrationResources above: a silent fallback hides a dead primary.
            discussionResources=realtime.resource_status(),
            # Full-duplex needs the same credentials as discussion *plus* a WebSocket that survives
            # the proxy. The flag is reported separately so the page can fall back to the one-shot
            # path rather than presenting a dead microphone button.
            duplex=realtime.is_enabled(),
            streamPath="/bookreader/stream",
            persists=db.is_configured(),
            # Ownership is only meaningful when people can sign in. The page uses these to decide
            # whether to show the two shelves and the publish controls at all.
            signIn=auth.is_configured(),
            signedIn=bool(viewer),
            user=viewer or None,
            voices=list(tts.VOICES),
            defaultVoice=tts.DEFAULT_VOICE,
            # The languages a book can be detected as, so the page can label one without carrying a
            # second copy of the list that would drift from the server's.
            languages=list(language.SUPPORTED),
            discussionVoice=realtime.DEFAULT_VOICE,
            formats=sorted(extract.SUPPORTED_EXTENSIONS),
            maxUploadMb=32,
        )

    @bp.route("/books")
    def books():
        """The library, split into other people's public books and the viewer's own.

        Each book carries this listener's own position when they have one, so the page can draw a
        progress bar per card without a request per card.
        """
        listener_id = store.clean_listener_id(request.args.get("listenerId", ""))
        try:
            shelves = store.list_library(**_access())
        except STORE_ERRORS:
            return jsonify(public=[], mine=[], persists=False)

        _stamp_progress(shelves, listener_id)
        return jsonify(public=shelves["public"], mine=shelves["mine"])

    @bp.route("/books/<book_id>/visibility", methods=["POST"])
    def visibility(book_id: str):
        """Publish a book or take it private again. Only its owner may.

        Answers 404 rather than 403 for a book that is not the caller's, so this route cannot be
        used to discover which ids exist.
        """
        if not auth.is_configured():
            return jsonify(error="Sign-in is not configured, so books have no owner."), 503

        viewer = _viewer()
        if not viewer:
            return jsonify(error="Sign in to change who can see your books."), 401

        # Rejected rather than quietly coerced: a client that asks for something unrecognised and
        # gets a 200 has no way to learn its book is not in the state it just requested.
        wanted = str(_body().get("visibility", "")).strip().lower()
        if wanted not in VISIBILITIES:
            return jsonify(error="Visibility must be 'public' or 'private'."), 400

        try:
            updated = store.set_visibility(
                book_id=book_id, owner_email=viewer, visibility=wanted
            )
        except STORE_ERRORS:
            return jsonify(error="The library is unavailable."), 503

        if updated is None:
            return jsonify(error="That book was not found."), 404
        return jsonify(book=updated)

    @bp.route("/books/<book_id>/title", methods=["POST"])
    def title(book_id: str):
        """Change a book's title. Only its owner may."""
        if not auth.is_configured():
            return jsonify(error="Sign-in is not configured, so books have no owner."), 503

        viewer = _viewer()
        if not viewer:
            return jsonify(error="Sign in to change your book's title."), 401

        wanted = _body().get("title")
        if not isinstance(wanted, str) or not wanted.strip():
            return jsonify(error="Title is required."), 400
        if len(wanted.strip()) > store.MAX_TITLE:
            return jsonify(error=f"Title must be {store.MAX_TITLE} characters or fewer."), 400

        try:
            updated = store.update_title(book_id=book_id, owner_email=viewer, title=wanted)
        except STORE_ERRORS:
            return jsonify(error="The library is unavailable."), 503
        except ValueError as exc:
            return jsonify(error=str(exc)), 400

        if updated is None:
            return jsonify(error="That book was not found."), 404
        return jsonify(book=updated)

    @bp.route("/upload", methods=["POST"])
    def upload():
        """Extract, split and store an uploaded book. Returns 201 with the new book."""
        # A book needs an owner before it can be private, so uploading requires signing in wherever
        # sign-in exists. Where it does not, there is nothing to attribute the book to and the old
        # anonymous behaviour stands.
        owner = _viewer()
        if auth.is_configured() and not owner:
            return jsonify(error="Sign in to add a book to your library."), 401

        uploaded = request.files.get("file")
        if uploaded is None or not uploaded.filename:
            return jsonify(error="No file was received."), 400

        filename = uploaded.filename
        raw = uploaded.read()
        if not raw:
            return jsonify(error="That file was empty."), 400

        # The extension is checked against the bytes, not on its own. A phone can hand over an EPUB
        # with a name the picker invented, and rejecting that on the name alone would be wrong when
        # the file is plainly an EPUB.
        if not extract.is_supported(filename) and not extract.sniff_format(raw):
            return (
                jsonify(
                    error=(
                        "That format is not supported. Upload an EPUB, PDF, Word or text file."
                    ),
                    formats=sorted(extract.SUPPORTED_EXTENSIONS),
                ),
                415,
            )

        try:
            parsed = extract.extract(raw, filename)
        except extract.ExtractError as exc:
            return jsonify(error=str(exc)), 422

        text = parsed["text"][:MAX_BOOK_CHARS]
        if not text.strip():
            hint = (
                " A scanned PDF holds images of pages rather than text, so there is nothing to "
                "narrate."
                if parsed["format"] == "pdf"
                else ""
            )
            return jsonify(error=f"No text could be read from that file.{hint}"), 422

        # The book's own structure decides the blocks: each chapter is split on its own so no block
        # ever straddles two chapters, which is what makes "jump to chapter" land on a sentence
        # start rather than in the middle of the previous chapter's last thought.
        sections = parsed.get("sections") or [{"title": "", "text": text}]
        if parsed.get("sections"):
            # `text` was capped at MAX_BOOK_CHARS; cap the sections to match, or the contents list
            # would promise chapters whose text was never stored.
            sections = _trim_sections(sections, MAX_BOOK_CHARS)

        block_texts, marks = blocking.split_sections(sections)
        if not block_texts:
            return jsonify(error="No readable text was found in that file."), 422

        # A book with no chapters of its own still needs somewhere to jump to, so evenly spaced
        # marks are generated and flagged as such — the page calls them an outline, not contents.
        generated = not marks
        if generated:
            marks = blocking.outline(block_texts)

        title = request.form.get("title") or parsed["title"]
        author = request.form.get("author") or parsed["author"]

        # Detected once, here, from the assembled text. Doing it at upload rather than at play time
        # means the voice is already right the first time somebody presses play, and the cost — a
        # scan of the first forty thousand characters — is paid on the one request that is already
        # slow rather than on every open.
        detected = language.detect(text)

        try:
            book = store.add_book(
                title=title,
                author=author,
                source_format=parsed["format"],
                source_name=filename,
                block_texts=block_texts,
                chapter_marks=marks,
                generated_outline=generated,
                owner_email=owner,
                language=detected,
            )
        except STORE_ERRORS:
            return jsonify(error="The library is unavailable, so the upload was not saved."), 503
        except ValueError as exc:
            return jsonify(error=str(exc)), 400

        return jsonify(book=book), 201

    @bp.route("/books/<book_id>")
    def book_detail(book_id: str):
        """Book metadata plus this listener's saved position."""
        listener_id = store.clean_listener_id(request.args.get("listenerId", ""))
        try:
            book = store.get_book(book_id, **_access())
        except STORE_ERRORS:
            return jsonify(error="The library is unavailable."), 503

        if book is None:
            return jsonify(error="That book was not found."), 404

        saved = None
        if listener_id:
            try:
                saved = store.get_progress(listener_id=listener_id, book_id=book_id)
            except STORE_ERRORS:
                saved = None

        # Chapters ride along with the book rather than needing their own request: the reader always
        # wants both, and a table of contents is a handful of rows. A book stored before the app
        # extracted chapters has none, so one is derived from its blocks on first open and kept.
        try:
            toc = store.list_chapters(book_id)
            if not toc:
                toc = store.backfill_chapters(book_id)
        except STORE_ERRORS:
            toc = []

        # Same idea for the language: a book uploaded before it was detected is labelled on first
        # open, from the text already stored. Its own failure is survivable — an unlabelled book
        # narrates with the multilingual voices, which is exactly the old behaviour.
        if not book.get("language"):
            try:
                detected = store.backfill_language(book_id)
            except STORE_ERRORS:
                detected = ""
            if detected:
                book["language"] = detected

        # The voices are sent with the book, not with the config, because which voices make sense
        # depends entirely on which book is open — a native Vietnamese voice reading English is
        # unusable, so offering it for an English book would be offering a broken choice.
        book_language = book.get("language") or ""
        return jsonify(
            book=book,
            blockIdx=saved or 0,
            resumed=saved is not None,
            chapters=toc,
            generatedOutline=bool(toc) and all(chapter["generated"] for chapter in toc),
            voices=list(tts.voices_for(book_language)),
            defaultVoice=tts.default_voice_for(book_language),
        )

    @bp.route("/books/<book_id>/share")
    def share_book(book_id: str):
        """The book's canonical deep link and the same link as a QR code."""
        try:
            book = store.get_book(book_id, **_access())
        except STORE_ERRORS:
            return jsonify(error="The library is unavailable."), 503
        if book is None:
            return jsonify(error="That book was not found."), 404

        url = share.share_url(book_id)
        return jsonify(
            bookId=book_id,
            title=book["title"],
            public=book.get("visibility") == store.PUBLIC,
            url=url,
            qr=share.qr_data_uri(url),
        )

    @bp.route("/books/<book_id>/blocks")
    def book_blocks(book_id: str):
        """A window of block text, for on-screen reading and highlighting."""
        start = _int_arg(request.args, "start", 0)
        count = _int_arg(request.args, "count", 20)
        try:
            if store.get_book(book_id, **_access()) is None:
                return jsonify(error="That book was not found."), 404
            return jsonify(blocks=store.list_blocks(book_id=book_id, start=start, count=count))
        except STORE_ERRORS:
            return jsonify(error="The library is unavailable."), 503

    @bp.route("/books/<book_id>/audio/<int:idx>")
    def book_audio(book_id: str, idx: int):
        """Narration for one block: a cache hit, or synthesize then cache.

        The cache is shared by every listener, which is the point — a public book is narrated once
        and is instant for everyone afterwards.
        """
        if not tts.is_enabled():
            return jsonify(error="Narration is not configured on the server."), 503

        # Narration is the book's words out loud, so it needs the same permission as the text. The
        # check comes before the cache lookup, or a private book could be read aloud straight from
        # a cache entry warmed while it was public.
        try:
            book = store.get_book(book_id, **_access())
            if book is None:
                return jsonify(error="That book was not found."), 404
        except STORE_ERRORS:
            return jsonify(error="The library is unavailable."), 503

        cache_control = _audio_cache_control(book)
        voice = _voice_for(book, request.args.get("voice"))

        try:
            cached = store.read_audio(book_id=book_id, idx=idx, voice=voice)
        except STORE_ERRORS:
            cached = None

        if cached:
            return Response(
                cached["audio"],
                mimetype=cached["mime"],
                headers={"Cache-Control": cache_control, "X-Cache": "hit"},
            )

        try:
            text = store.get_block_text(book_id=book_id, idx=idx)
        except STORE_ERRORS:
            return jsonify(error="The library is unavailable."), 503

        if text is None:
            return jsonify(error="That part of the book was not found."), 404

        try:
            audio, mime = tts.synthesize(text, voice)
        except tts.TtsError as exc:
            return jsonify(error=str(exc)), 502

        try:
            store.write_audio(book_id=book_id, idx=idx, voice=voice, data=audio, mime=mime)
        except STORE_ERRORS:
            # Caching is an optimisation; the listener still gets their audio.
            pass

        return Response(
            audio,
            mimetype=mime,
            headers={"Cache-Control": cache_control, "X-Cache": "miss"},
        )

    @bp.route("/books/<book_id>/progress", methods=["GET", "POST"])
    def progress(book_id: str):
        """Read or save the listener's position, as a block index."""
        if request.method == "GET":
            listener_id = store.clean_listener_id(request.args.get("listenerId", ""))
            if not listener_id:
                return jsonify(error="A listener id is required."), 400
            try:
                saved = store.get_progress(listener_id=listener_id, book_id=book_id)
            except STORE_ERRORS:
                return jsonify(blockIdx=0, saved=False, persists=False)
            return jsonify(blockIdx=saved or 0, saved=saved is not None)

        payload = _body()
        listener_id = store.clean_listener_id(payload.get("listenerId", ""))
        if not listener_id:
            return jsonify(error="A listener id is required."), 400

        block_idx = _int_arg(payload, "blockIdx", -1)
        if block_idx < 0:
            return jsonify(error="A block index is required."), 400

        try:
            store.save_progress(
                listener_id=listener_id, book_id=book_id, block_idx=block_idx
            )
        except STORE_ERRORS:
            return jsonify(saved=False, persists=False)
        except ValueError as exc:
            return jsonify(error=str(exc)), 400

        return jsonify(saved=True, blockIdx=block_idx)

    @bp.route("/books/<book_id>/discussion")
    def discussion(book_id: str):
        listener_id = store.clean_listener_id(request.args.get("listenerId", ""))
        if not listener_id:
            return jsonify(messages=[])
        try:
            return jsonify(
                messages=store.list_discussion(listener_id=listener_id, book_id=book_id)
            )
        except STORE_ERRORS:
            return jsonify(messages=[], persists=False)

    @bp.route("/books/<book_id>/discussion/clear", methods=["POST"])
    def discussion_clear(book_id: str):
        payload = _body()
        listener_id = store.clean_listener_id(payload.get("listenerId", ""))
        try:
            store.clear_discussion(listener_id=listener_id, book_id=book_id)
        except STORE_ERRORS:
            pass
        return "", 204

    @bp.route("/books/<book_id>/discuss", methods=["POST"])
    def discuss(book_id: str):
        """One spoken question about the book, answered aloud in context of where the listener is."""
        if not realtime.is_enabled():
            return jsonify(error="Discussion is not configured on the server."), 503

        payload = _body()
        listener_id = store.clean_listener_id(payload.get("listenerId", ""))
        block_idx = max(0, _int_arg(payload, "blockIdx", 0))

        # The book is resolved before the audio is decoded: there is no point spending the decode on
        # a book the caller may not read, and it keeps the permission check first on every path.
        try:
            book = store.get_book(book_id, **_access())
        except STORE_ERRORS:
            return jsonify(error="The library is unavailable."), 503
        if book is None:
            return jsonify(error="That book was not found."), 404

        pcm = _decode_audio(payload.get("audio"))
        if not pcm:
            return jsonify(error="No audio was received."), 400

        # Only text up to the current block — this is the whole of the spoiler protection.
        try:
            excerpt = store.text_up_to(
                book_id=book_id, idx=block_idx, max_chars=realtime.CONTEXT_CHARS
            )
        except STORE_ERRORS:
            excerpt = ""

        history: list[tuple[str, str]] = []
        if listener_id:
            try:
                history = [
                    (row["role"], row["text"])
                    for row in store.list_discussion(listener_id=listener_id, book_id=book_id)
                ]
            except STORE_ERRORS:
                history = []

        try:
            result = realtime.discuss(
                pcm,
                title=book["title"],
                author=book["author"] or "",
                excerpt=excerpt,
                position=_position_phrase(block_idx, book["blockCount"] or 1),
                history=history,
                voice=realtime.clean_voice(payload.get("voice")),
            )
        except realtime.DiscussError as exc:
            return jsonify(error=str(exc)), 502

        if not result["heard"]:
            return jsonify(skipped=True), 200

        if listener_id:
            try:
                store.add_discussion(
                    listener_id=listener_id, book_id=book_id, role="user", text=result["heard"]
                )
                if result["reply"]:
                    store.add_discussion(
                        listener_id=listener_id,
                        book_id=book_id,
                        role="assistant",
                        text=result["reply"],
                    )
            except (STORE_ERRORS + (ValueError,)):
                # Persistence failed; the answer is still good, so return it unstored.
                pass

        return jsonify(
            heard=result["heard"],
            reply=result["reply"],
            audio=base64.b64encode(result["audio"]).decode() if result["audio"] else "",
            mime="audio/wav",
            # Which resource and deployment actually answered. With a pool behind this, a
            # reply served by the backup is otherwise indistinguishable from one that was not.
            deployment=result.get("deployment", ""),
            resource=result.get("resource", ""),
        )
