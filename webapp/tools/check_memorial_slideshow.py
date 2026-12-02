"""Memorial — prove the slideshow actually plays, and that sound is never lost silently.

**Dev-only.** It drives a real Chromium through Playwright, which is deliberately *not* in
``webapp/requirements.txt``: nothing in production needs a browser. It seeds a memorial straight
into the database, watches it in two browsers, and deletes it again.

    pip install playwright && playwright install chromium
    python webapp\\tools\\check_memorial_slideshow.py --base-url http://127.0.0.1:8000

Why a browser and not a reading of the JavaScript. The whole feature the task asked for — "play the
audio alongside the pictures as a slideshow" — lives in behaviour that no server test can see, and
its failure modes are all quiet:

* **The photographs not advancing at all.** A cross-fade is opacity on stacked elements, so a broken
  timer looks exactly like a memorial with one photograph. Nothing errors.
* **Autoplay refused with nobody told.** ``audio.play()`` returns a promise that *rejects* when the
  browser wants a gesture first. Ignore it and the memorial opens mute, forever, with no control on
  screen and no message — the visitor simply never learns there was a recording. The refusal is
  staged in the page (``BLOCK_AUTOPLAY``) rather than asked of Chromium, for a reason worth reading
  before changing it back.
* **The overlay appearing when it was not needed**, which is the mirror image: a memorial that
  demands a click it could have skipped.
* **The pause control not stopping the show**, so a visitor who wants to look at one photograph
  cannot.
* **The reading not being what starts.** The memorial's details and story are read aloud when the
  slideshow starts, and that reading is stored like any other track — *appended*, so it is last in
  the database. If the player stops putting it first, a visitor gets the family's music and is never
  told whose memorial they are looking at. Nothing errors; there is simply sound, so it looks fine.
* **The page no longer asking for the reading at all.** It is requested on every visit, because only
  the server knows whether the stored one still matches the words on the page. Lose that request and
  every memorial keeps whatever reading it happens to have — or none — and again, nothing errors.
"""

from __future__ import annotations

import argparse
import math
import os
import struct
import sys
import wave

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import io  # noqa: E402

from dotenv import load_dotenv  # noqa: E402
from PIL import Image  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

# This tool talks to the database directly rather than through the app, so it has to read the
# environment itself — importing ``store`` does not bring ``app.py``'s load_dotenv() with it.
load_dotenv()

from memorial import narration, store  # noqa: E402

FAILURES: list[str] = []

OWNER = "slideshow-check@example.com"

# Staging the browser's autoplay refusal, rather than asking Chromium to perform it.
#
# This check used to launch a second browser with `--autoplay-policy=user-gesture-required`, having
# first removed Playwright's own `no-user-gesture-required` default. **That stopped working, and it
# stopped working silently**: as of Chromium 151 neither the bundled headless shell nor the new
# headless mode refuses `play()` under either flag, so the browser simply played the audio, the page
# never needed its overlay, and the two checks below failed while the app was perfectly correct — a
# verification tool reporting a bug in the thing it is verifying is worse than one that is missing.
#
# What the app actually promises is not "Chromium blocks this" but "when `play()` rejects, the page
# offers a way through". So that is what is staged here, in the page itself: `play()` is refused with
# the real `NotAllowedError` until a genuine user gesture has been seen, which is the whole of the
# contract and is now immune to a browser flag changing meaning again. The gesture is observed on
# `pointerdown` in the capture phase, so it is recorded before any click handler runs.
BLOCK_AUTOPLAY = """
(() => {
  let gesture = false;
  const seen = () => { gesture = true; };
  window.addEventListener('pointerdown', seen, true);
  window.addEventListener('keydown', seen, true);
  const play = HTMLMediaElement.prototype.play;
  HTMLMediaElement.prototype.play = function () {
    if (!gesture) {
      return Promise.reject(new DOMException(
        "play() failed because the user didn't interact with the document first.",
        'NotAllowedError'));
    }
    return play.apply(this, arguments);
  };
})();
"""


def check(name: str, ok: bool, detail: str = "") -> None:
    line = ("  PASS  " if ok else "  FAIL  ") + name + (f" :: {detail}" if detail else "")
    # A tribute carries an emoji gesture, and a Windows console is cp1252 — printing the detail
    # verbatim raises UnicodeEncodeError and takes the whole run down at the last check.
    print(line.encode("ascii", "replace").decode("ascii"))
    if not ok:
        FAILURES.append(name)


def photo_bytes(colour: tuple[int, int, int]) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (480, 320), colour).save(buffer, format="PNG")
    return buffer.getvalue()


def wav_bytes(seconds: float = 3.0, rate: int = 8000) -> bytes:
    """A real, quiet sine tone. A browser will only *play* something it can decode, so a fake
    header would make the autoplay test pass for the wrong reason."""
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        frames = bytearray()
        for index in range(int(rate * seconds)):
            value = int(2000 * math.sin(2 * math.pi * 220 * index / rate))
            frames += struct.pack("<h", value)
        handle.writeframes(bytes(frames))
    return buffer.getvalue()


def seed() -> tuple[str, str]:
    """Build a memorial to watch, and return ``(memorial_id, reading_media_id)``.

    The reading is seeded **already current** — its stored key matches the words on the page — so the
    page's request for it is answered from the database and this check never waits on Azure, or
    spends money, to find out whether the player puts the reading first. That is the property being
    tested here; whether one can be *made* is `check_memorial.py`'s job.

    Its bytes are a real WAV rather than a stub, because a browser only plays what it can decode and
    the autoplay checks below would otherwise pass for the wrong reason.
    """
    page = store.create_page(
        name="Slideshow Check",
        headline="Seeded by check_memorial_slideshow.py",
        born="1940",
        died="2026",
        story="A first paragraph.\n\nA second paragraph.",
        slide_seconds=store.MIN_SLIDE_SECONDS,  # 3s — the fastest the app allows, to keep this quick
        created_by=OWNER,
    )
    for index, colour in enumerate(((190, 60, 60), (60, 150, 90), (70, 90, 200))):
        store.add_media(
            memorial_id=page["id"],
            kind="image",
            data=photo_bytes(colour),
            mime="image/png",
            source_name=f"seed-{index}.png",
            caption=f"Caption {index + 1}",
        )
    store.add_media(
        memorial_id=page["id"],
        kind="audio",
        data=wav_bytes(),
        mime="audio/wav",
        source_name="seed.wav",
    )
    # Stored last, exactly as a real one is, so "the reading plays first" is a claim about the player
    # rather than about the order rows happen to come back in.
    reading = store.replace_narration(
        memorial_id=page["id"],
        data=wav_bytes(30.0),  # long enough that it is still playing throughout the checks below
        mime="audio/wav",
        caption="Read aloud by Ava",
        key=narration.reading_key(narration.reading_text(page)),
        voice=narration.DEFAULT_VOICE,
    )
    return page["id"], reading["id"]


def active_index(page) -> int:
    return page.evaluate(
        """() => {
            const slides = [...document.querySelectorAll('.mm-slide')];
            return slides.findIndex((slide) => slide.dataset.active === 'true');
        }"""
    )


def open_memorial(browser, base_url: str, memorial_id: str, init_script: str | None = None):
    page = browser.new_page(viewport={"width": 900, "height": 900})
    # Added before the navigation, or it runs too late to intercept the page's first play().
    if init_script:
        page.add_init_script(init_script)
    page.goto(f"{base_url.rstrip('/')}/memorial/m/{memorial_id}", wait_until="domcontentloaded")
    page.wait_for_selector(".mm[data-view='page']", timeout=15000)
    page.wait_for_selector(".mm-slide", timeout=15000)
    return page


def test_directory(browser, base_url: str, memorial_id: str) -> None:
    print("\n1. The memorial is findable and its card is a real link")
    page = browser.new_page(viewport={"width": 900, "height": 900})
    page.goto(base_url.rstrip("/") + "/memorial", wait_until="domcontentloaded")
    page.wait_for_selector(".mm-card", timeout=15000)
    card = page.query_selector(f".mm-card[href='/memorial/m/{memorial_id}']")
    check("the memorial appears in the directory", card is not None)
    if card:
        check("its card is an anchor, so it works with JS off", card.evaluate("(n) => n.tagName") == "A")
        check(
            "the card shows a cover photograph",
            card.query_selector("img.mm-card-cover") is not None,
        )
    page.close()


def test_plays(browser, base_url: str, memorial_id: str, reading_id: str) -> None:
    print("\n2. The photographs advance on their own, and the sound plays")
    page = open_memorial(browser, base_url, memorial_id)

    check("three photographs are staged", len(page.query_selector_all(".mm-slide")) == 3)
    check("the first is showing", active_index(page) == 0, str(active_index(page)))
    check("its caption is shown", page.inner_text("#mm-caption").strip() == "Caption 1")

    page.wait_for_function("() => document.querySelector('.mm-slide[data-active=\"true\"]') "
                           "!== document.querySelectorAll('.mm-slide')[0]", timeout=12000)
    check("it advanced without a click", active_index(page) == 1, str(active_index(page)))
    check("the caption followed it", page.inner_text("#mm-caption").strip() == "Caption 2")

    # This browser was launched with the autoplay restriction lifted, so sound must simply be on.
    state = page.evaluate(
        """() => {
            const audio = document.getElementById('mm-audio');
            return {src: audio.getAttribute('src') || '', paused: audio.paused,
                    time: audio.currentTime,
                    overlay: !document.getElementById('mm-begin').hidden};
        }"""
    )
    check("the audio track is loaded", "/memorial/api/media/" in state["src"], state["src"])
    check("and it is the reading, which is what the show opens with",
          reading_id in state["src"], state["src"])
    check("it is playing", state["paused"] is False)
    check("and has actually advanced", state["time"] > 0, str(state["time"]))
    check("no overlay is shown when none is needed", state["overlay"] is False)

    print("\n3. A visitor can take control")
    page.click("#mm-playpause")
    frozen = active_index(page)
    page.wait_for_timeout(4500)
    check("pause really stops the slideshow", active_index(page) == frozen, str(active_index(page)))
    check("and pauses the sound", page.evaluate("() => document.getElementById('mm-audio').paused"))

    page.click("#mm-next")
    check("next moves on", active_index(page) == (frozen + 1) % 3, str(active_index(page)))
    page.click("#mm-prev")
    check("previous moves back", active_index(page) == frozen, str(active_index(page)))

    page.click(".mm-dot:nth-child(3)")
    check("a dot jumps straight to a photograph", active_index(page) == 2, str(active_index(page)))

    page.click("#mm-playpause")
    check("play resumes the sound", page.evaluate(
        "() => !document.getElementById('mm-audio').paused"))

    print("\n4. The page reads as a memorial, not a gallery")
    check("their name is the heading", page.inner_text("#mm-name").strip() == "Slideshow Check")
    check("the lifespan is shown", "1940" in page.inner_text("#mm-dates"))
    check("the story is rendered as paragraphs",
          len(page.query_selector_all("#mm-story p")) == 2,
          str(len(page.query_selector_all("#mm-story p"))))
    check("a visitor gets no owner tools", page.query_selector("#mm-owner-tools").is_hidden())
    check("but is offered a way to leave a tribute",
          page.query_selector("#mm-tribute-form").is_visible())
    page.close()


def test_reading_first(browser, base_url: str, memorial_id: str, reading_id: str) -> None:
    print("\n2b. The reading is what the slideshow opens with")
    page = browser.new_page(viewport={"width": 900, "height": 900})
    asked: list[str] = []

    def watch(request):
        if request.method == "POST" and request.url.endswith("/narration"):
            asked.append(request.url)

    # Registered before the navigation, or the request that matters has already been and gone.
    page.on("request", watch)
    page.goto(f"{base_url.rstrip('/')}/memorial/m/{memorial_id}", wait_until="domcontentloaded")
    page.wait_for_selector(".mm-slide", timeout=15000)
    page.wait_for_timeout(1500)

    check("the page asks the server for the reading", bool(asked), str(asked))
    src = page.evaluate("() => document.getElementById('mm-audio').getAttribute('src') || ''")
    check(
        "and opens with it, not with the family's own track",
        reading_id in src,
        src,
    )
    check(
        "the reading is not set to loop",
        page.evaluate("() => document.getElementById('mm-audio').loop") is False,
    )

    # A eulogy has an end. What must *not* happen is it starting over; what should happen is the
    # family's own recording taking over from it. Seeking to the last moment rather than waiting out
    # the recording keeps this quick — and exercises the range requests the audio depends on.
    page.evaluate(
        """() => {
            const audio = document.getElementById('mm-audio');
            if (audio.duration && isFinite(audio.duration)) audio.currentTime = audio.duration - 0.15;
        }"""
    )
    try:
        page.wait_for_function(
            "(id) => !(document.getElementById('mm-audio').getAttribute('src') || '').includes(id)",
            arg=reading_id,
            timeout=20000,
        )
        moved_to = page.evaluate("() => document.getElementById('mm-audio').getAttribute('src') || ''")
        check(
            "when it finishes the family's own track follows it",
            "/memorial/api/media/" in moved_to and reading_id not in moved_to,
            moved_to,
        )
    except Exception as error:  # noqa: BLE001 - a timeout here is the finding, not a crash
        check("when it finishes the family's own track follows it", False, str(error)[:120])
    page.close()


def test_reading_is_made(browser, base_url: str) -> None:
    """A memorial nobody has narrated still speaks — this is the whole request, in a browser.

    `check_memorial.py` proves the endpoint makes a reading; this proves the *page* asks for one it
    does not have, waits for it, and plays it when it lands. That last step is its own code path
    (`adoptReading`), it only ever runs on a memorial that has just been created or edited, and if
    it broke, the visit would look exactly like a memorial whose family never added sound.
    """
    print("\n2c. A memorial with no reading gets one, without anyone asking for it")
    if not narration.is_enabled():
        print("  SKIP  no Speech resource configured — the live reading is not exercised")
        return

    row = store.create_page(
        name="Unread Memorial",
        headline="Nobody pressed a button",
        born="1951",
        died="2024",
        story="He mended clocks, and never hurried.",
        slide_seconds=store.MIN_SLIDE_SECONDS,
        created_by=OWNER,
    )
    store.add_media(
        memorial_id=row["id"],
        kind="image",
        data=photo_bytes((120, 120, 140)),
        mime="image/png",
        source_name="only.png",
    )
    try:
        page = open_memorial(browser, base_url, row["id"])
        check(
            "it starts with no sound at all",
            not page.evaluate(
                "() => (document.getElementById('mm-audio').getAttribute('src') || '')"
            ),
        )
        try:
            # Synthesis is a real call to Azure through the Speech pool, and a long story is sent in
            # pieces, so this is generous on purpose.
            page.wait_for_function(
                "() => (document.getElementById('mm-audio').getAttribute('src') || '')"
                ".includes('/memorial/api/media/')",
                timeout=120000,
            )
        except Exception as error:  # noqa: BLE001 - the timeout is the finding
            check("a reading arrives on its own", False, str(error)[:140])
            page.close()
            return
        state = page.evaluate(
            """() => {
                const audio = document.getElementById('mm-audio');
                return {src: audio.getAttribute('src') || '', paused: audio.paused};
            }"""
        )
        check("a reading arrives on its own", "/memorial/api/media/" in state["src"], state["src"])
        check("and starts playing without a click", state["paused"] is False)

        generated = [item for item in store.list_media(row["id"]) if item["narration"]]
        check("exactly one generated reading was stored", len(generated) == 1, str(len(generated)))
        check(
            "and it is the one the page is playing",
            bool(generated) and generated[0]["id"] in state["src"],
            state["src"],
        )
        page.close()
    finally:
        store.delete_page(row["id"])


def test_autoplay_blocked(browser, base_url: str, memorial_id: str) -> None:
    print("\n5. When the browser refuses sound, the page says so and offers it")
    page = open_memorial(browser, base_url, memorial_id, init_script=BLOCK_AUTOPLAY)
    page.wait_for_timeout(1200)

    state = page.evaluate(
        """() => {
            const audio = document.getElementById('mm-audio');
            return {paused: audio.paused, overlay: !document.getElementById('mm-begin').hidden};
        }"""
    )
    check("sound was blocked, as this browser was configured to", state["paused"] is True)
    check("so the page offers 'Play with sound' rather than failing silently", state["overlay"] is True)

    check(
        "the photographs still run, because they need no permission",
        page.wait_for_function(
            "() => document.querySelector('.mm-slide[data-active=\"true\"]') "
            "!== document.querySelectorAll('.mm-slide')[0]",
            timeout=12000,
        )
        is not None,
    )

    # A click is a gesture, which is the whole point of the overlay.
    page.click("#mm-begin")
    page.wait_for_timeout(600)
    state = page.evaluate(
        """() => {
            const audio = document.getElementById('mm-audio');
            return {paused: audio.paused, overlay: !document.getElementById('mm-begin').hidden};
        }"""
    )
    check("one tap starts the sound", state["paused"] is False)
    check("and the overlay gets out of the way", state["overlay"] is False)
    page.close()


def test_tribute(browser, base_url: str, memorial_id: str) -> None:
    print("\n6. Leaving a tribute is one gesture and a few words")
    page = open_memorial(browser, base_url, memorial_id)
    page.click(".mm-token[data-token='candle']")
    check("the gesture registers", page.get_attribute(".mm-token[data-token='candle']", "aria-pressed") == "true")
    page.fill("#mm-author", "A Playwright Visitor")
    page.fill("#mm-body", "We remember them.")
    page.click("#mm-tribute-submit")
    page.wait_for_selector(".mm-tribute", timeout=10000)
    text = page.inner_text(".mm-tribute")
    check("it appears immediately", "A Playwright Visitor" in text and "We remember them." in text, text[:120])
    check("the composer is cleared", page.input_value("#mm-body") == "")
    page.reload(wait_until="domcontentloaded")
    page.wait_for_selector(".mm-tribute", timeout=15000)
    check("and it survives a reload", "A Playwright Visitor" in page.inner_text(".mm-tribute"))
    page.close()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    args = parser.parse_args()

    memorial_id, reading_id = seed()
    print(f"Seeded memorial {memorial_id} at {args.base_url}/memorial/m/{memorial_id}")
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(
                args=["--autoplay-policy=no-user-gesture-required"]
            )
            try:
                test_directory(browser, args.base_url, memorial_id)
                test_plays(browser, args.base_url, memorial_id, reading_id)
                test_reading_first(browser, args.base_url, memorial_id, reading_id)
                test_reading_is_made(browser, args.base_url)
                # Sound refused until a gesture — staged in the page (see BLOCK_AUTOPLAY), because
                # asking Chromium to refuse no longer works and did not say so.
                test_autoplay_blocked(browser, args.base_url, memorial_id)
                test_tribute(browser, args.base_url, memorial_id)
            finally:
                browser.close()
    finally:
        store.delete_page(memorial_id)

    print("\n" + ("ALL CHECKS PASSED" if not FAILURES else f"{len(FAILURES)} FAILED:"))
    for failure in FAILURES:
        print("  - " + failure)
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
