from dataclasses import dataclass


@dataclass(frozen=True)
class SubApp:
    """A sub-app surfaced on the home page."""

    name: str
    description: str
    url: str
    tag: str = ""


SUB_APPS: list[SubApp] = []
