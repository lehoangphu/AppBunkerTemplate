from dataclasses import dataclass


@dataclass(frozen=True)
class SubApp:
    """A sub-app surfaced on the home page.

    ``short_name`` and ``theme_color`` also feed the app's installable-PWA identity (see
    ``pwa.py``): ``short_name`` is the home-screen label and ``theme_color`` tints the icon and the
    standalone status bar. Both are optional — an app that omits them gets its full ``name`` and the
    platform default colour.

    ``lock_zoom`` disables pinch-zoom and the iOS tap-to-zoom for this app by tightening its
    viewport (``maximum-scale=1, user-scalable=no``). Use it for phone-style, app-like UIs where a
    fixed full-screen layout matters; leave it off for text-heavy reading apps where zoom aids
    readability. iOS honours it only for installed PWAs (Safari tabs ignore it by design); Android
    honours it everywhere.
    """

    name: str
    description: str
    url: str
    tag: str = ""
    short_name: str = ""
    theme_color: str = ""
    lock_zoom: bool = False


SUB_APPS: list[SubApp] = [
    SubApp(
        name="TranslatorDemo",
        description=(
            "Talk in your language and everyone else hears theirs — face to face on one "
            "device, or in an online meeting room."
        ),
        url="/translatordemo",
        short_name="Translator",
        theme_color="#2b7cd3",
    ),
    SubApp(
        name="Translator for Vietnamese",
        description=(
            "A Vietnamese-first voice translator powered by the GPT realtime model, with a "
            "Vietnamese ⇄ English interface toggle."
        ),
        url="/vietnamese",
        short_name="Vietnamese",
        theme_color="#da251d",
    ),
    SubApp(
        name="VoiceAssistant",
        description=(
            "Talk to a hands-free voice assistant powered by the GPT realtime model — it "
            "listens, answers out loud, and remembers your conversation."
        ),
        url="/voiceassistant",
        tag="In development",
        short_name="Voice",
        theme_color="#6b5bd6",
        lock_zoom=True,
    ),
    SubApp(
        name="Book Reader",
        description=(
            "Upload a book and listen to it read aloud — then pause any time to talk about it "
            "with an AI that knows exactly how far you have got."
        ),
        url="/bookreader",
        tag="In development",
        short_name="Book Reader",
        theme_color="#3d8f4e",
    ),
    SubApp(
        name="LegalRally",
        description=(
            "Turn the commute into a time-trial: lock in the ETA, then race a clock that never "
            "moves — where speeding voids the run rather than winning it."
        ),
        url="/legalrally",
        tag="In development",
        short_name="LegalRally",
        theme_color="#1f6feb",
        lock_zoom=True,
    ),
    SubApp(
        name="MeetingApp",
        description=(
            "A Teams-style Chat and Calendar behind Google sign-in — find anyone in your "
            "organisation and see your day at a glance."
        ),
        url="/meetingapp",
        tag="In development",
        short_name="MeetingApp",
        theme_color="#5b5fc7",
        lock_zoom=True,
    ),
]
