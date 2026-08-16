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

   **Every star name is in this layer too** (:data:`_STAR_EN`) — all ~106 of them, plus the lưu
   ("L.") and tứ hóa compounds built from them. A star name is a proper noun with one right answer,
   so leaving it to the model was wrong twice over: it cost a model round-trip per cold chart, and
   because terms are translated in independent batches the model could not see the names it had
   already used. It duly collided — *Heavenly Noble* for both Thiên Việt and Thiên Quý, *Heavenly
   Void* for both Thiên Hư and Thiên Không, *Solitary Star* for both Cô Thần and Quả Tú — leaving an
   English reader with no way to tell two different stars apart on their own chart. The table below
   is unique by assertion and carries the transliteration in parentheses, so every label on an
   English chart identifies exactly one star and can be cross-referenced to the Vietnamese reading.

2. **terra (gpt-5.6-terra)** translates only what the glossary cannot: the free-text highlights
   (personality seed, element note, bone-weight text, nạp âm bản mệnh, ruleset disclaimer). The model
   is *grounded* by handing it the glossary as a reference so its terminology stays consistent with
   the deterministic part. Following the platform rule, when terra is unconfigured this layer simply
   does nothing: :func:`translate_chart` returns the glossary-only map, the English page still renders
   with its structural terms in English and the remaining proper nouns fall back to Vietnamese rather
   than 500-ing.

Results are cached per Vietnamese term for the life of the process. With the star vocabulary now
deterministic, a chart typically reaches the model for a handful of free-text lines or not at all.
"""

from __future__ import annotations

import json
import re
import threading
from concurrent.futures import ThreadPoolExecutor

from . import llm
from .lunar import CAN, CHI
from .tuvi import (
    ELEMENTS,
    HOUR_LABELS,
    PALACE_NAMES,
    TEN_GOD_ORDER,
    _BAC_SI,
    _BR_WORD,
    _CUC_NAME,
    _HOA_LABEL,
    _STAR_ELEMENT,
    _THAI_TUE,
    _TRANG_SINH,
)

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

# The five thập thần relations, grouped exactly as the engine groups them (tuvi.TEN_GOD_ORDER). They
# ride along with the element chips on the summary card, so they need the same deterministic
# treatment a palace or a brightness grade gets — the transliteration is kept in parentheses because
# these are the terms a reader will meet again in any other Ten Gods material.
_TEN_GOD_EN = {
    "Tỷ Kiếp": "Peers (Tỷ Kiếp)",
    "Thực Thương": "Output (Thực Thương)",
    "Tài": "Wealth (Tài)",
    "Quan Sát": "Authority (Quan Sát)",
    "Ấn": "Resource (Ấn)",
}

# The twelve birth-hour labels, matching the JS `HOURS_BY_LANG.en` table verbatim so the chart and
# the input dropdown agree.
_HOUR_EN = [
    "Rat (23:00–01:00)", "Ox (01:00–03:00)", "Tiger (03:00–05:00)", "Cat (05:00–07:00)",
    "Dragon (07:00–09:00)", "Snake (09:00–11:00)", "Horse (11:00–13:00)", "Goat (13:00–15:00)",
    "Monkey (15:00–17:00)", "Rooster (17:00–19:00)", "Dog (19:00–21:00)", "Pig (21:00–23:00)",
]

# --- Star names: one canonical, unique English name per star -------------------------------------
#
# Every star the engine can place, with its established Purple Star Astrology name followed by the
# Vietnamese transliteration. Two rules make this table what it is, and both were paid for:
#
# * **The English half must be unique.** Left to the model, several distinct stars came back sharing
#   one English name (Thiên Việt / Thiên Quý both "Heavenly Noble", Thiên Hư / Thiên Không both
#   "Heavenly Void", Cô Thần / Quả Tú both "Solitary Star"), because the ~106 terms are translated in
#   independent batches and nothing carried the names already used from one batch to the next. Two
#   stars with one name is not a wording quibble on a bilingual chart: the stars mean different
#   things, and the English reader has no way to tell which one a palace holds. ``_assert_unique``
#   below fails the import rather than let a duplicate ship.
# * **The transliteration stays.** Keeping "(Thiên Việt)" in the label lets a reader match the
#   English board against the Vietnamese reading star by star, which is exactly what someone
#   checking a chart does.
_STAR_EN = {
    # Fourteen chính tinh (major stars).
    "Tử Vi": "Emperor (Tử Vi)",
    "Thiên Cơ": "Heavenly Mechanism (Thiên Cơ)",
    "Thái Dương": "Sun (Thái Dương)",
    "Vũ Khúc": "Martial Wealth (Vũ Khúc)",
    "Thiên Đồng": "Heavenly Harmony (Thiên Đồng)",
    "Liêm Trinh": "Chastity (Liêm Trinh)",
    "Thiên Phủ": "Heavenly Treasury (Thiên Phủ)",
    "Thái Âm": "Moon (Thái Âm)",
    "Tham Lang": "Greedy Wolf (Tham Lang)",
    "Cự Môn": "Giant Gate (Cự Môn)",
    "Thiên Tướng": "Heavenly Minister (Thiên Tướng)",
    "Thiên Lương": "Heavenly Sustainer (Thiên Lương)",
    "Thất Sát": "Seven Killings (Thất Sát)",
    "Phá Quân": "Army Breaker (Phá Quân)",
    # Lục cát tinh and the other headline helpers.
    "Tả Phụ": "Left Assistant (Tả Phụ)",
    "Hữu Bật": "Right Assistant (Hữu Bật)",
    "Văn Xương": "Literary Eminence (Văn Xương)",
    "Văn Khúc": "Literary Arts (Văn Khúc)",
    "Thiên Khôi": "Heavenly Chief (Thiên Khôi)",
    "Thiên Việt": "Heavenly Halberd (Thiên Việt)",
    "Lộc Tồn": "Wealth Preserver (Lộc Tồn)",
    "Thiên Mã": "Heavenly Horse (Thiên Mã)",
    # Lục sát tinh (the six malefics).
    "Kình Dương": "Goat Blade (Kình Dương)",
    "Đà La": "Hindrance (Đà La)",
    "Hỏa Tinh": "Fire Star (Hỏa Tinh)",
    "Linh Tinh": "Bell Star (Linh Tinh)",
    "Địa Không": "Earth Void (Địa Không)",
    "Địa Kiếp": "Earth Robbery (Địa Kiếp)",
    # Phụ tinh — the wider minor-star set.
    "Đào Hoa": "Peach Blossom (Đào Hoa)",
    "Hồng Loan": "Red Matrimony (Hồng Loan)",
    "Thiên Hỷ": "Heavenly Joy (Thiên Hỷ)",
    "Thiên Khốc": "Heavenly Weeping (Thiên Khốc)",
    "Thiên Hư": "Heavenly Emptiness (Thiên Hư)",
    "Thiên Không": "Sky Void (Thiên Không)",
    "Cô Thần": "Lonely Star (Cô Thần)",
    "Quả Tú": "Widowed Star (Quả Tú)",
    "Long Trì": "Dragon Pond (Long Trì)",
    "Phượng Các": "Phoenix Pavilion (Phượng Các)",
    "Hoa Cái": "Imperial Canopy (Hoa Cái)",
    "Kiếp Sát": "Robbery Killing (Kiếp Sát)",
    "Phá Toái": "Broken Fragment (Phá Toái)",
    "Thiên Đức": "Heavenly Virtue (Thiên Đức)",
    "Nguyệt Đức": "Moon Virtue (Nguyệt Đức)",
    "Thiên Tài": "Heavenly Talent (Thiên Tài)",
    "Thiên Thọ": "Heavenly Longevity (Thiên Thọ)",
    "Thiên Hình": "Heavenly Punishment (Thiên Hình)",
    "Thiên Diêu": "Heavenly Charm (Thiên Diêu)",
    "Thiên Y": "Heavenly Physician (Thiên Y)",
    "Thiên Giải": "Heavenly Resolver (Thiên Giải)",
    "Địa Giải": "Earthly Resolver (Địa Giải)",
    "Giải Thần": "Resolving Spirit (Giải Thần)",
    "Tam Thai": "Three Terraces (Tam Thai)",
    "Bát Tọa": "Eight Seats (Bát Tọa)",
    "Ân Quang": "Grace Light (Ân Quang)",
    "Thiên Quý": "Heavenly Nobility (Thiên Quý)",
    "Thiên Quan": "Heavenly Official (Thiên Quan)",
    "Thiên Phúc": "Heavenly Blessing (Thiên Phúc)",
    "Thiên Trù": "Heavenly Kitchen (Thiên Trù)",
    "Lưu Hà": "Flowing River (Lưu Hà)",
    "Thai Phụ": "Terrace Support (Thai Phụ)",
    "Phong Cáo": "Imperial Edict (Phong Cáo)",
    "Đẩu Quân": "Dipper Commander (Đẩu Quân)",
    "Thiên La": "Heaven's Net (Thiên La)",
    "Địa Võng": "Earth's Net (Địa Võng)",
    "Thiên Thương": "Heavenly Injury (Thiên Thương)",
    "Thiên Sứ": "Heavenly Envoy (Thiên Sứ)",
    "Quốc Ấn": "State Seal (Quốc Ấn)",
    "Đường Phù": "Hall Talisman (Đường Phù)",
    # Tuần / Triệt — the two voids that cut a palace.
    "Tuần": "Decade Void (Tuần)",
    "Triệt": "Severing Void (Triệt)",
    # Vòng Tràng Sinh — the twelve life stages.
    "Trường Sinh": "Birth (Trường Sinh)",
    "Mộc Dục": "Bathing (Mộc Dục)",
    "Quan Đới": "Coming of Age (Quan Đới)",
    "Lâm Quan": "Officialdom (Lâm Quan)",
    "Đế Vượng": "Prime (Đế Vượng)",
    "Suy": "Decline (Suy)",
    "Bệnh": "Illness (Bệnh)",
    "Tử": "Death (Tử)",
    "Mộ": "Tomb (Mộ)",
    "Tuyệt": "Extinction (Tuyệt)",
    "Thai": "Conception (Thai)",
    "Dưỡng": "Nurture (Dưỡng)",
    # Vòng Thái Tuế — the twelve annual-cycle stars.
    "Thái Tuế": "Grand Duke (Thái Tuế)",
    "Thiếu Dương": "Lesser Yang (Thiếu Dương)",
    "Tang Môn": "Mourning Gate (Tang Môn)",
    "Thiếu Âm": "Lesser Yin (Thiếu Âm)",
    "Quan Phù": "Official Talisman (Quan Phù)",
    "Tử Phù": "Death Talisman (Tử Phù)",
    "Tuế Phá": "Year Breaker (Tuế Phá)",
    "Long Đức": "Dragon Virtue (Long Đức)",
    "Bạch Hổ": "White Tiger (Bạch Hổ)",
    # Named "Phúc Đức (TT)" by the engine so it cannot be confused with the Phúc Đức *palace*; the
    # English keeps that separation ("Fortune Virtue" vs the palace's "Fortune").
    "Phúc Đức (TT)": "Fortune Virtue (Phúc Đức)",
    "Điếu Khách": "Mourning Guest (Điếu Khách)",
    "Trực Phù": "Attending Talisman (Trực Phù)",
    # Vòng Bác Sĩ — the twelve Lộc Tồn cycle stars.
    "Bác Sĩ": "Erudite (Bác Sĩ)",
    "Lực Sĩ": "Strongman (Lực Sĩ)",
    "Thanh Long": "Azure Dragon (Thanh Long)",
    "Tiểu Hao": "Minor Loss (Tiểu Hao)",
    "Tướng Quân": "General (Tướng Quân)",
    "Tấu Thư": "Memorial Scribe (Tấu Thư)",
    "Phi Liêm": "Flying Wind (Phi Liêm)",
    "Hỷ Thần": "Joy Deity (Hỷ Thần)",
    "Bệnh Phù": "Illness Talisman (Bệnh Phù)",
    "Đại Hao": "Major Loss (Đại Hao)",
    "Phục Binh": "Ambush Soldier (Phục Binh)",
    "Quan Phủ": "Magistrate (Quan Phủ)",
}

# The four transformations. They reach the display as a compound — "Hóa Khoa (Tả Phụ)" natally and
# "L.Hóa Khoa (Văn Xương)" for the viewing year — so they are resolved by pattern, not looked up
# whole, and the star inside the brackets is translated with the table above.
_HOA_EN = {
    "Hóa Lộc": "Transformation of Wealth",
    "Hóa Quyền": "Transformation of Power",
    "Hóa Khoa": "Transformation of Status",
    "Hóa Kỵ": "Transformation of Obstruction",
}

# A lưu (annual) star carries the engine's "L." prefix; in English it is spelled out, because "L."
# means nothing to an English reader and the legend is the only thing that would explain it.
_LUU_PREFIX_EN = "Annual "

_HOA_COMPOUND = re.compile(r"^(Hóa (?:Lộc|Quyền|Khoa|Kỵ)) \((.+)\)$")


def _build_glossary() -> dict:
    glossary: dict[str, str] = {}
    glossary.update(_PALACE_EN)
    glossary.update(_ELEMENT_EN)
    glossary.update(_BRIGHT_EN)
    glossary.update(_CUC_EN)
    glossary.update(_TEN_GOD_EN)
    glossary.update(_STAR_EN)
    # The bare hóa labels. The *compound* form ("Hóa Khoa (Tả Phụ)") is resolved by pattern below and
    # is unaffected by this, but the school-choice disclosure names a label on its own, and without
    # this it would be the one Vietnamese word left in an English summary.
    glossary.update(_HOA_EN)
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
assert set(TEN_GOD_ORDER) <= set(_TEN_GOD_EN), "thập thần names drifted from the glossary"

# The star vocabulary the engine owns as importable lists — the fourteen chính tinh and the three
# twelve-star cycles. A star added to any of them without an English name would silently fall back to
# the model (and to the collisions this table exists to prevent), so it fails the import instead.
assert set(_STAR_ELEMENT) <= set(_STAR_EN), "major star names drifted from the glossary"
assert set(_TRANG_SINH) <= set(_STAR_EN), "vòng Tràng Sinh names drifted from the glossary"
assert set(_THAI_TUE) <= set(_STAR_EN), "vòng Thái Tuế names drifted from the glossary"
assert set(_BAC_SI) <= set(_STAR_EN), "vòng Bác Sĩ names drifted from the glossary"
assert set(_HOA_LABEL) <= set(_HOA_EN), "tứ hóa labels drifted from the glossary"

# The point of the table: no two stars may share an English name. A duplicate is invisible on the
# Vietnamese chart and indistinguishable on the English one, which is precisely the bug it caused.
_DUPLICATE_EN = sorted(
    name for name in set(_STAR_EN.values()) if list(_STAR_EN.values()).count(name) > 1
)
assert not _DUPLICATE_EN, f"two stars share one English name: {_DUPLICATE_EN}"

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
    # The thập thần column and the day master's state are shown on the summary card, so they need an
    # English rendering exactly like the star names do — otherwise an English reader gets a card that
    # is half translated. Only the TOKENS are collected: the card composes its own sentence from
    # them, because handing the model the whole sentence let it render Mão as "Rabbit" while the
    # chips beside it said "Cat". The engine's monthNote/rootNote prose stays server-side, for the
    # model brief, where it is read in Vietnamese anyway.
    for god in (balance.get("tenGods") or {}).values():
        add(god)
    day_master = balance.get("dayMaster") or {}
    add(day_master.get("can"))
    add(day_master.get("element"))
    add(day_master.get("monthBranch"))
    add(day_master.get("monthStage"))
    for root in day_master.get("roots") or []:
        add(root.get("branch"))
        add(root.get("stage"))

    # The strength card renders each verdict's gates, and it composes its own sentence from these
    # tokens for exactly the reason stated above. The verdict word and the seasonal state are not
    # collected: ``strength.py`` already ships an English label for both, so translating them here
    # would be a second, competing source for a word whose whole point is having one.
    strength_verdicts = [balance.get("dayMasterStrength") or {}]
    strength_verdicts.extend((balance.get("tenGodStrength") or {}).values())
    for verdict in strength_verdicts:
        if not verdict:
            continue
        add(verdict.get("element"))
        add(verdict.get("can"))
        add(verdict.get("tenGod"))
        add(verdict.get("monthBranch"))
        add(verdict.get("monthElement"))
        for gate in verdict.get("gates") or []:
            for item in gate.get("items") or []:
                add(item.get("branch"))
                add(item.get("can"))
                add(item.get("pillar"))
                add(item.get("relation"))
                for stem in item.get("stems") or []:
                    add(stem)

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

    # The school-choice disclosure (Mậu/Canh/Nhâm tứ hóa) is rendered in the summary, so its stars,
    # palaces, branches and hóa labels need English too. The school *names* are proper nouns and are
    # deliberately left in Vietnamese. Every term here resolves from the glossary, so this adds no
    # model call.
    variances = list(chart.get("tuHoaVariance") or [])
    for period in chart.get("daiVan") or []:
        variances.extend(period.get("tuHoaVariance") or [])
    for item in variances:
        for key in ("label", "can", "star", "palace", "branchName", "altStar", "altPalace", "altBranchName"):
            add(item.get(key))

    # The brightness disclosure is rendered in the summary the same way, so its stars, palaces,
    # branches and both grades need English too. Table names are proper nouns and stay Vietnamese.
    for item in chart.get("brightnessVariance") or []:
        for key in ("star", "palace", "branchName", "grade", "altGrade"):
            add(item.get(key))

    return list(seen.keys())


# --- Translation ----------------------------------------------------------------------------------

def _resolve_local(term: str) -> str | None:
    """Translate a term from the glossary or cache alone, tokenising space-separated compounds.

    Returns ``None`` when the term needs the model (free-text prose). Star names never do: the two
    shapes the engine builds from them — the "L." lưu prefix and the "Hóa X (Star)" compound — are
    resolved here from :data:`_STAR_EN`, so an annual transformation reads "Annual Transformation of
    Status (Literary Eminence)" deterministically instead of being re-invented per batch.
    """
    if term in _GLOSSARY:
        return _GLOSSARY[term]
    with _CACHE_LOCK:
        if term in _CACHE:
            return _CACHE[term]
    # A lưu star: the engine's "L." prefix on any other resolvable name.
    if term.startswith("L."):
        inner = _resolve_local(term[2:].strip())
        if inner is not None:
            return _LUU_PREFIX_EN + inner
        return None
    # A tứ hóa compound: "Hóa Khoa (Tả Phụ)". The star inside the brackets is named in English too,
    # without its transliteration, so the label does not nest two sets of parentheses.
    match = _HOA_COMPOUND.match(term)
    if match:
        label, star = match.group(1), match.group(2)
        star_en = _STAR_EN.get(star)
        star_en = star_en.split(" (")[0] if star_en else star
        return f"{_HOA_EN[label]} ({star_en})"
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
    "astrological terminology. Star names are already resolved deterministically by the app, so what "
    "reaches you is prose: translate the full meaning into fluent English, keeping it concise. If an "
    "item does contain a star name, render it as \"English name (Vietnamese)\" — e.g. \"Tử Vi\" -> "
    "\"Emperor (Tử Vi)\", \"Thất Sát\" -> \"Seven Killings (Thất Sát)\" — and never give two "
    "different stars the same English name. Use this reference glossary for consistency and DO NOT "
    "contradict it:\n"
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
    + list(_TEN_GOD_EN.items())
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
