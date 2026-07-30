"""The languages a participant can choose.

Each language needs four distinct identifiers, and they genuinely differ — note that Chinese
recognises as ``zh-CN`` but translates to ``zh-Hans``. Do not collapse them.

Adding a language is a one-line change to ``_TABLE`` and nothing else.
"""

from __future__ import annotations

from dataclasses import dataclass

# code, label, recognition locale, translation target, female voice, male voice
_TABLE = (
    ("en", "English", "en-US", "en", "en-US-JennyNeural", "en-US-GuyNeural"),
    ("vi", "Vietnamese", "vi-VN", "vi", "vi-VN-HoaiMyNeural", "vi-VN-NamMinhNeural"),
    ("es", "Spanish", "es-ES", "es", "es-ES-ElviraNeural", "es-ES-AlvaroNeural"),
    ("fr", "French", "fr-FR", "fr", "fr-FR-DeniseNeural", "fr-FR-HenriNeural"),
    ("zh", "Chinese (Mandarin)", "zh-CN", "zh-Hans", "zh-CN-XiaoxiaoNeural", "zh-CN-YunxiNeural"),
    ("ja", "Japanese", "ja-JP", "ja", "ja-JP-NanamiNeural", "ja-JP-KeitaNeural"),
    ("ko", "Korean", "ko-KR", "ko", "ko-KR-SunHiNeural", "ko-KR-InJoonNeural"),
    ("de", "German", "de-DE", "de", "de-DE-KatjaNeural", "de-DE-ConradNeural"),
)


@dataclass(frozen=True)
class Language:
    code: str
    """Canonical key used everywhere in our own API and storage."""

    label: str
    locale: str
    """Passed to the recognizer as the speaker's recognition language."""

    translation: str
    """Passed to ``addTargetLanguage()`` and used to read results back."""

    female_voice: str
    male_voice: str

    def to_client(self) -> dict:
        return {
            "code": self.code,
            "label": self.label,
            "locale": self.locale,
            "translation": self.translation,
            "voices": {
                # The default is the same voice as female; Auto detection starts here.
                "default": self.female_voice,
                "female": self.female_voice,
                "male": self.male_voice,
            },
        }


LANGUAGES: tuple[Language, ...] = tuple(Language(*row) for row in _TABLE)

BY_CODE: dict[str, Language] = {language.code: language for language in LANGUAGES}


def as_client_payload() -> list[dict]:
    return [language.to_client() for language in LANGUAGES]


def get(code) -> dict | None:
    """Look up one language for the API layer, returning ``None`` for anything unknown."""
    language = BY_CODE.get(code.strip()) if isinstance(code, str) else None
    return language.to_client() if language else None


def targets_for(codes, exclude: str = "") -> list[tuple[str, str]]:
    """De-duplicated ``(code, label)`` pairs for the languages a room needs, minus the speaker."""
    seen: list[tuple[str, str]] = []
    taken: set[str] = {exclude}
    for code in codes:
        language = BY_CODE.get(code) if isinstance(code, str) else None
        if language and language.code not in taken:
            taken.add(language.code)
            seen.append((language.code, language.label))
    return seen
