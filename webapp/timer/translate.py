"""Lazy Vietnamese/English text translation through the configured Luna deployment."""

from __future__ import annotations

from fate_reader import llm


def is_enabled() -> bool:
    return bool(llm.endpoint() and llm._key() and llm.deployment())


def translate(text: str, source: str, target: str) -> str:
    if not is_enabled():
        raise RuntimeError("Translation is not configured.")
    if source not in ("vi", "en") or target not in ("vi", "en") or source == target:
        raise ValueError("Unsupported translation language.")
    instructions = (
        f"Translate the user's timer text from {source} to {target}. "
        "Return only the translation, preserving meaning, tone, paragraph breaks, and punctuation. "
        "Do not explain or add quotation marks."
    )
    return llm._respond(instructions, text, 4000, timeout=45).strip()
