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
        description="Translate text between languages.",
        url="/translator",
        tag="In development",
    ),
]
