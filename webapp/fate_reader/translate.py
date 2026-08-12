"""English translation of a cast chart's Vietnamese display strings, for the English UI.

The chart engine (``tuvi.py``) is Vietnamese to the bone: every star, palace, earthly branch,
heavenly stem, element, brightness grade and the plain-language highlights come out as Vietnamese
proper nouns and prose. The UI is bilingual, but switching it to English only ever translated the
*static* chrome and the AI readings — the computed chart board and its summary still showed
Vietnamese. This module closes that gap so the English page is genuinely all-English.

Two layers, deliberately separated, mirroring the app's degradation rule:

1. **A curated anchor glossary** (:data:`_GLOSSARY`) covers the fixed, finite vocabulary — the twelve
   palaces, the ten stems, the twelve branches, the five elements, the five brightness grades, the
   six cục and the twelve birth-hours — with the *same* English terms the rest of the app already
   uses (see ``compare.py``'s ``_CHI_EN`` / ``_ELEMENT_EN`` and the JS hour table). This part is
   instant, deterministic and always available, even when the model is down.

2. **terra (gpt-5.6-terra)** translates everything the glossary cannot: the ~100 star names (rendered
   with their canonical Purple Star Astrology / Zi Wei Dou Shu names) and the free-text highlights
   (personality seed, element note, bone-weight text, nạp âm bản mệnh, ruleset disclaimer). The model
   is *grounded* by handing it the glossary as a reference so its terminology stays consistent with
   the deterministic part. Following the platform rule, when terra is unconfigured this layer simply
   does nothing: :func:`translate_chart` returns the glossary-only map, the English page still renders
   with its structural terms in English and the remaining proper nouns fall back to Vietnamese rather
   than 500-ing.

Results are cached per Vietnamese term for the life of the process. The star vocabulary is finite and
shared across charts, so after warming almost every term is a cache hit and only genuinely novel
prose reaches the model — keeping the feature fast and cheap.
"""

from __future__ import annotations

import json
import threading
from concurrent.futures import ThreadPoolExecutor

from . import llm
from .lunar import CAN, CHI
from .tuvi import ELEMENTS, HOUR_LABELS, PALACE_NAMES, _BR_WORD, _CUC_NAME

# --- The anchor glossary: fixed vocabulary, translated deterministically --------------------------

# Earthly branches follow the app's existing convention (compare.py / the JS hour table), which uses
# the Vietnamese zodiac — note Mão is the **Cat**, not the Rabbit.
_CHI_EN = ["Rat", "Ox", "Tiger", "Cat", "Dragon", "Snake",
           "Horse", "Goat", "Monkey", "Rooster", "Dog", "Pig"]

# Heavenly stems as polarity + element, the standard English rendering.
_CAN_EN = [
    "Yang Wood", "Yin Wood", "Yang Fire", "Yin Fire", "Yang Earth",
    "Yin Earth", "Yang Metal", "Yin Metal", "Yang Water", "Yin Water",
]

_ELEMENT_EN = {"Kim": "Metal", "Mộc": "Wood", "Thủy": "Water", "Hỏa": "Fire", "Thổ": "Earth"}

# The twelve palaces, standard Purple Star Astrology English names.
_PALACE_EN = {
    "Mệnh": "Life",
    "Huynh Đệ": "Siblings",
    "Phu Thê": "Spouse",
    "Tử Tức": "Children",
    "Tài Bạch": "Wealth",
    "Tật Ách": "Health",
    "Thiên Di": "Travel",
    "Nô Bộc": "Friends",
    "Quan Lộc": "Career",
    "Điền Trạch": "Property",
    "Phúc Đức": "Fortune",
    "Phụ Mẫu": "Parents",
}

# The five brightness grades, as a concise English word (shown in the star tooltip).
_BRIGHT_EN = {
    "Miếu": "Exalted",
    "Vượng": "Prosperous",
    "Đắc": "Favorable",
    "Bình": "Neutral",
    "Hãm": "Fallen",
}

# The six ngũ hành cục.
_CUC_EN = {
    "Thủy Nhị Cục": "Water 2 Bureau",
    "Mộc Tam Cục": "Wood 3 Bureau",
    "Kim Tứ Cục": "Metal 4 Bureau",
    "Thổ Ngũ Cục": "Earth 5 Bureau",
    "Hỏa Lục Cục": "Fire 6 Bureau",
}

# The twelve birth-hour labels, matching the JS `HOURS_BY_LANG.en` table verbatim so the chart and
# the input dropdown agree.
_HOUR_EN = [
    "Rat (23:00–01:00)", "Ox (01:00–03:00)", "Tiger (03:00–05:00)", "Cat (05:00–07:00)",
    "Dragon (07:00–09:00)", "Snake (09:00–11:00)", "Horse (11:00–13:00)", "Goat (13:00–15:00)",
    "Monkey (15:00–17:00)", "Rooster (17:00–19:00)", "Dog (19:00–21:00)", "Pig (21:00–23:00)",
]


def _build_glossary() -> dict:
    glossary: dict[str, str] = {}
    glossary.update(_PALACE_EN)
    glossary.update(_ELEMENT_EN)
    glossary.update(_BRIGHT_EN)
    glossary.update(_CUC_EN)
    for vi, en in zip(CHI, _CHI_EN):
        glossary[vi] = en
    for vi, en in zip(CAN, _CAN_EN):
        glossary[vi] = en
    for vi, en in zip(HOUR_LABELS, _HOUR_EN):
        glossary[vi] = en
    # A couple of fixed phrases the engine emits verbatim.
    glossary["ngũ hành khá cân bằng"] = "the five elements are fairly balanced"
    glossary["vô chính diệu"] = "no major star"
    return glossary


_GLOSSARY = _build_glossary()

# Sanity: the imported constants must line up with the glossary the module ships with, so a change to
# the engine's vocabulary is caught here rather than silently leaving Vietnamese on the page.
assert set(PALACE_NAMES) <= set(_PALACE_EN), "palace names drifted from the glossary"
assert set(ELEMENTS) <= set(_ELEMENT_EN), "element names drifted from the glossary"
assert set(_BR_WORD.values()) <= set(_BRIGHT_EN), "brightness words drifted from the glossary"
assert set(_CUC_NAME.values()) <= set(_CUC_EN), "cục names drifted from the glossary"

# --- Per-term cache of model translations ---------------------------------------------------------

_CACHE: dict[str, str] = {}
_CACHE_LOCK = threading.Lock()
# Smaller batches translated concurrently: the cold path (a chart with a fresh star vocabulary) is
# ~150 terms, so a few parallel calls cut its wall-clock roughly in proportion. Kept modest so a
# single chart never opens more than a handful of connections to terra.
_MAX_TERMS_PER_CALL = 40
_MAX_PARALLEL_BATCHES = 4


class TranslateError(RuntimeError):
    """Raised when the model cannot be reached or returns nothing usable."""


def is_enabled() -> bool:
    """The full (LLM-backed) translation needs terra; the glossary works regardless."""
    return llm.is_enabled()


# --- Collecting the Vietnamese strings a chart shows ----------------------------------------------

def collect_terms(chart: dict) -> list[str]:
    """Every Vietnamese display string the English chart board / summary / export would show.

    Deterministic order, de-duplicated, so the map is stable and the cache key set is small.
    """
    seen: dict[str, None] = {}

    def add(value) -> None:
        if isinstance(value, str):
            text = value.strip()
            if text:
                seen.setdefault(text, None)

    lunar = chart.get("lunar") or {}
    add(lunar.get("yearName"))

    add(chart.get("hourName"))
    add(chart.get("cucName"))
    for key in ("menh", "than"):
        node = chart.get(key) or {}
        add(node.get("branchName"))

    for palace in chart.get("palaces") or []:
        add(palace.get("name"))
        add(palace.get("branchName"))
        add(palace.get("can"))
        for star in palace.get("stars") or []:
            add(star.get("name"))
            add(star.get("bright"))

    balance = chart.get("elementBalance") or {}
    for key in (balance.get("counts") or {}):
        add(key)
    add(balance.get("strongest"))
    add(balance.get("weakest"))
    for note in balance.get("notes") or []:
        add(note)

    highlights = chart.get("highlights") or {}
    add(highlights.get("elementNote"))
    add(highlights.get("personality"))
    for star in highlights.get("menhStars") or []:
        add(star)

    for pillar in chart.get("pillars") or []:
        add(pillar.get("name"))

    ban_menh = chart.get("banMenh") or {}
    add(ban_menh.get("name"))
    add(ban_menh.get("element"))

    can_luong = chart.get("canLuong") or {}
    add(can_luong.get("text"))

    add(chart.get("menhChu"))
    add(chart.get("thanChu"))
    add(chart.get("laiNhanCung"))

    view = chart.get("viewYear") or {}
    add(view.get("yearName"))

    ruleset = chart.get("ruleset") or {}
    add(ruleset.get("disclaimer"))

    return list(seen.keys())


# --- Translation ----------------------------------------------------------------------------------

def _resolve_local(term: str) -> str | None:
    """Translate a term from the glossary or cache alone, tokenising space-separated compounds.

    Returns ``None`` when the term needs the model (an unknown star name or free-text prose).
    """
    if term in _GLOSSARY:
        return _GLOSSARY[term]
    with _CACHE_LOCK:
        if term in _CACHE:
            return _CACHE[term]
    # A compound of known tokens, e.g. a year/pillar name "Canh Ngọ" (stem + branch).
    tokens = term.split()
    if len(tokens) > 1 and all(tok in _GLOSSARY for tok in tokens):
        return " ".join(_GLOSSARY[tok] for tok in tokens)
    return None


def translate_terms(terms: list[str]) -> dict:
    """Translate a list of Vietnamese terms to English, returning a ``{vi: en}`` map.

    Glossary and cache hits are resolved instantly; the remainder is sent to terra in one batch and
    cached. When terra is unconfigured, only the locally resolvable terms are translated (the map
    simply omits the rest, so the client falls back to the Vietnamese original).
    """
    result: dict[str, str] = {}
    pending: list[str] = []
    for term in terms:
        local = _resolve_local(term)
        if local is not None:
            result[term] = local
        else:
            pending.append(term)

    if pending and llm.is_enabled():
        batches = [
            pending[start : start + _MAX_TERMS_PER_CALL]
            for start in range(0, len(pending), _MAX_TERMS_PER_CALL)
        ]
        if len(batches) == 1:
            merged = [_llm_translate(batches[0])]
        else:
            workers = min(_MAX_PARALLEL_BATCHES, len(batches))
            with ThreadPoolExecutor(max_workers=workers) as pool:
                merged = list(pool.map(_llm_translate, batches))
        with _CACHE_LOCK:
            for translated in merged:
                for vi, en in translated.items():
                    if en:
                        _CACHE[vi] = en
        for translated in merged:
            result.update({vi: en for vi, en in translated.items() if en})
    return result


def translate_chart(chart: dict) -> dict:
    """Collect every Vietnamese display string in a chart and translate it to English."""
    return translate_terms(collect_terms(chart))


_INSTRUCTIONS = (
    "You are a professional translator specialising in Tử Vi Đẩu Số (Zi Wei Dou Shu / Purple Star "
    "Astrology). Translate each Vietnamese item into precise, natural English using the correct "
    "astrological terminology. For a star name, give its established English/Purple Star name and, "
    "when helpful, keep the transliteration in parentheses, e.g. \"Tử Vi\" -> \"Emperor (Tử Vi)\", "
    "\"Thất Sát\" -> \"Seven Killings (Thất Sát)\", \"Vũ Khúc\" -> \"Martial Wealth (Vũ Khúc)\". "
    "Keep each translation concise. For sentences or phrases, translate the full meaning into fluent "
    "English. Use this reference glossary for consistency and DO NOT contradict it:\n"
    "{glossary}\n"
    "Return ONLY a JSON array of strings: the English translation of each input item, in the SAME "
    "order and the SAME length as the input array. No object, no keys, no commentary."
)

# A compact reference so the model's star/prose terminology agrees with the deterministic part.
_GLOSSARY_HINT = "; ".join(
    f"{vi} = {en}"
    for vi, en in list(_PALACE_EN.items())
    + list(_ELEMENT_EN.items())
    + list(_BRIGHT_EN.items())
    + list(_CUC_EN.items())
)


def _llm_translate(terms: list[str]) -> dict:
    """Translate a batch of terms with terra, returning ``{vi: en}`` for the ones it rendered."""
    instructions = _INSTRUCTIONS.format(glossary=_GLOSSARY_HINT)
    payload = json.dumps(terms, ensure_ascii=False)
    try:
        raw = llm._respond(instructions, payload, 4000)  # noqa: SLF001 — shared model transport.
    except llm.LLMError as exc:
        raise TranslateError(str(exc)) from exc

    values = _parse_string_array(raw)
    out: dict[str, str] = {}
    for i, term in enumerate(terms):
        if i < len(values):
            english = values[i]
            if isinstance(english, str) and english.strip():
                out[term] = english.strip()
    if not out:
        raise TranslateError("The model returned no usable translations.")
    return out


def _parse_string_array(text: str) -> list:
    """Pull a JSON array of strings out of the model's reply, tolerant of stray wrapping."""
    text = (text or "").strip()
    if not text:
        return []
    for candidate in (text, _slice_array(text)):
        if not candidate:
            continue
        try:
            parsed = json.loads(candidate)
        except ValueError:
            continue
        if isinstance(parsed, list):
            return parsed
        if isinstance(parsed, dict):
            # Some models wrap the array under a single key despite the instruction.
            for value in parsed.values():
                if isinstance(value, list):
                    return value
    return []


def _slice_array(text: str) -> str:
    start = text.find("[")
    end = text.rfind("]")
    if start != -1 and end != -1 and end > start:
        return text[start : end + 1]
    return ""
