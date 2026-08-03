from dataclasses import dataclass


@dataclass(frozen=True)
class SubApp:
    """A sub-app surfaced on the home page."""

    name: str
    description: str
    url: str
    tag: str = ""


SUB_APPS: list[SubApp] = [
    SubApp(
        name="TranslatorDemo",
        description=(
            "Talk in your language and everyone else hears theirs — face to face on one "
            "device, or in an online meeting room."
        ),
        url="/translatordemo",
    ),
    SubApp(
        name="Translator for Vietnamese",
        description=(
            "A Vietnamese-first voice translator powered by the GPT realtime model, with a "
            "Vietnamese ⇄ English interface toggle."
        ),
        url="/vietnamese",
    ),
    SubApp(
        name="VoiceAssistant",
        description=(
            "Talk to a hands-free voice assistant powered by the GPT realtime model — it "
            "listens, answers out loud, and remembers your conversation."
        ),
        url="/voiceassistant",
        tag="In development",
    ),
    SubApp(
        name="Book Reader",
        description=(
            "Upload a book and listen to it read aloud — then pause any time to talk about it "
            "with an AI that knows exactly how far you have got."
        ),
        url="/bookreader",
        tag="In development",
    ),
    SubApp(
        name="LegalRally",
        description=(
            "Turn the commute into a time-trial: lock in the ETA, then race a clock that never "
            "moves — where speeding voids the run rather than winning it."
        ),
        url="/legalrally",
        tag="In development",
    ),
    SubApp(
        name="MeetingApp",
        description=(
            "A Teams-style Chat and Calendar behind Google sign-in — find anyone in your "
            "organisation and see your day at a glance."
        ),
        url="/meetingapp",
        tag="In development",
    ),
]
