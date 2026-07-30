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
            "Talk in your language and everyone else hears theirs — face to face on one "
            "device, or in an online meeting room."
        ),
        url="/translator",
    ),
]
