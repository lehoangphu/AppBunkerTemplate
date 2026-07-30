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
        name="Translator",
        description=(
            "Join a voice room, pick your language, and hear everyone else speak it. "
            "Speech is recognised and played back in your browser."
        ),
        url="/translator",
    ),
]
