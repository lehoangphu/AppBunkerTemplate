"""Turn a spoken sentence into the birth fields the chart form asks for.

The reading form wants ngày / tháng / năm (and, while someone is already talking, giờ, phút and
giới tính). Typing six values on a phone is the slowest part of getting a chart, so the form takes
them by voice — the same platform dictation engine the "Hỏi đáp" box runs on (``static/js/
dictation.js``), pointed at this parser instead of at the chat.

**Rules first, the model only for the gaps.** That ordering is the whole design and it is not a
performance decision:

* Azure Speech transcribes Vietnamese dates as digits almost all of the time
  ("ngày 6 tháng 5 năm 1987"), and a date is a closed, checkable shape. A regex that reads it is
  right every time, costs nothing, and — the part that matters — **keeps working when luna is
  unconfigured or down**. Speech alone is enough to fill the form, so the capability is reported on
  ``speech.is_enabled()`` alone (``voiceBirth`` in ``/fate_reader/config``) rather than on the
  chat's ``voice``, which needs both.
* What rules genuinely cannot do is the long tail: numbers spoken as words in an unusual shape, a
  sentence that puts the year first, a speaker who says "sinh năm tám bảy". So when the rules leave
  ngày, tháng or năm unknown *and* the model is available, :func:`parse` asks luna for the missing
  pieces and merges them in — never overwriting anything the rules were sure of, because a
  deterministic hit is better evidence than a generated one.

Nothing here raises for bad speech. An unparseable sentence returns an empty ``fields`` with
``matched`` false, and the caller tells the reader what it heard so they can correct it by hand.
Losing the words is the one outcome a dictation feature must not have.
"""

from __future__ import annotations

import logging
import re

_log = logging.getLogger(__name__)

# Vietnamese number words, including the spoken variants ("mốt" for one after a ten, "lăm"/"nhăm"
# for five, "tư" for four, "bẩy" for seven). Only 0–10 are listed: everything above is built by
# _vi_number below, which is how "mười chín" and "tám mươi bảy" are read.
_VI_UNITS = {
    "không": 0, "linh": 0, "lẻ": 0,
    "một": 1, "mốt": 1,
    "hai": 2,
    "ba": 3,
    "bốn": 4, "tư": 4,
    "năm": 5, "lăm": 5, "nhăm": 5,
    "sáu": 6,
    "bảy": 7, "bẩy": 7,
    "tám": 8,
    "chín": 9,
}

_EN_UNITS = {
    "zero": 0, "oh": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13,
    "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18,
    "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60,
    "seventy": 70, "eighty": 80, "ninety": 90,
}

_EN_MONTHS = {
    "january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6,
    "july": 7, "august": 8, "september": 9, "october": 10, "november": 11, "december": 12,
}

# "ngày", "mùng"/"mồng" (the spoken form for the first ten days of a month), and the two together —
# "ngày mùng một" is ordinary speech, and a keyword that stops at "ngày" would then try to read
# "mùng" as the number.
_DAY_KW = r"(?:ngày|mùng|mồng)(?:\s+(?:mùng|mồng))?"
_MONTH_KW = r"tháng"
_YEAR_KW = r"năm"

_MIN_YEAR = 1900
_MAX_YEAR = 2100


def _norm(raw: str) -> str:
    """Lower-case, strip punctuation that never carries meaning here, and pad with spaces.

    Padding matters: every pattern below anchors on ``(?:^|\\s)`` so a number at the very start of
    the sentence is still a whole token, and Vietnamese diacritics make ``\\b`` unreliable (``\\b``
    is ASCII word characters, so ``\\bnữ\\b`` never matched — the bug V1 hit and this avoids by
    matching on whitespace instead).
    """
    text = (raw or "").lower()
    text = text.replace(",", " ").replace(";", " ")
    text = re.sub(r"(\d+)(?:st|nd|rd|th)\b", r"\1", text)
    text = re.sub(r"\s+", " ", text).strip()
    return f" {text} "


def _vi_number(phrase: str) -> int | None:
    """Read a Vietnamese number phrase — either a compound value or a run of spoken digits.

    Two spoken forms reach the same year and both are common:

    * ``một nghìn chín trăm tám mươi bảy`` — a compound number, read positionally;
    * ``một chín tám bảy`` — the digits, one at a time, which is how most people say a year.

    The digit-run reading is tried when the phrase is nothing but unit words, because that is the
    only case where it is unambiguous; otherwise the compound reader runs.

    ``trăm`` and ``mươi`` scale **the digit immediately before them**, not everything read so far —
    ``chín trăm tám mươi bảy`` is 900 + 80 + 7. Scaling the running total instead turns 987 into
    9080, which is the shape of bug that makes a birth year land silently out of range.
    """
    words = [w for w in re.split(r"\s+", phrase.strip()) if w]
    if not words:
        return None

    # A run of bare unit words is read as digits: "một chín tám bảy" -> 1987, "tám bảy" -> 87.
    if all(w in _VI_UNITS for w in words) and len(words) >= 2:
        digits = "".join(str(_VI_UNITS[w]) for w in words)
        try:
            return int(digits)
        except ValueError:
            return None

    total = 0        # completed thousands
    section = 0      # the current 0-999 block
    pending: int | None = None   # a digit waiting to learn its magnitude
    seen = False
    for word in words:
        if word in ("nghìn", "ngàn"):
            total += (section + (pending or 0) or 1) * 1000
            section = 0
            pending = None
            seen = True
        elif word == "trăm":
            section += (pending if pending is not None else 1) * 100
            pending = None
            seen = True
        elif word == "mươi":
            section += (pending if pending is not None else 1) * 10
            pending = None
            seen = True
        elif word == "mười":
            if pending is not None:
                section += pending
                pending = None
            section += 10
            seen = True
        elif word in ("linh", "lẻ"):
            seen = True
        elif word in _VI_UNITS:
            if pending is not None:
                section += pending
            pending = _VI_UNITS[word]
            seen = True
        elif word == "và":
            continue
        else:
            break
    if not seen:
        return None
    return total + section + (pending or 0)


def _en_number(phrase: str) -> int | None:
    words = [w for w in re.split(r"[\s-]+", phrase.strip()) if w and w != "and"]
    if not words:
        return None
    if all(w in _EN_UNITS and _EN_UNITS[w] < 10 for w in words) and len(words) >= 2:
        return int("".join(str(_EN_UNITS[w]) for w in words))
    total = 0
    current = 0
    seen = False
    for word in words:
        if word == "thousand":
            total += (current or 1) * 1000
            current = 0
            seen = True
        elif word == "hundred":
            current = (current or 1) * 100
            seen = True
        elif word in _EN_UNITS:
            current += _EN_UNITS[word]
            seen = True
        else:
            break
    if not seen:
        return None
    return total + current


def _after_keyword(text: str, keyword: str, lang: str, low: int, high: int,
                   max_words: int) -> int | None:
    """The number that follows a field keyword, as digits or as words.

    Digits win, because Speech emits them and they cannot be misread.

    The word reader is bounded two ways, and both bounds are load-bearing:

    * ``max_words`` — how many tokens a value of *this* field can plausibly occupy. A month is at
      most two words ("mười hai"); a year is up to eight ("một nghìn chín trăm tám mươi bảy"). It
      is what stops ``tháng năm năm một nghìn…`` reading the year into the month.
    * ``low``/``high`` — the field's own range. Candidates are tried longest-first and the first one
      that *fits the field* wins, so ``tháng chín năm một chín tám bảy`` reads nine rather than the
      six-digit run that starts at the same place.
    """
    reader = _en_number if lang == "en" else _vi_number
    # Every occurrence of the keyword is tried, not just the first, because "năm" is both the word
    # for *year* and the word for *five*: in "tháng năm năm một nghìn chín trăm tám mươi bảy" the
    # first one is the month's value and only the second introduces the year. Stopping at the first
    # match reads the year as 5 or as nothing at all.
    for pattern, convert in (
        (r"\s+(?:là\s+|is\s+)?(\d{1,4})(?:\s|$)", int),
        (r"\s+((?:[a-zà-ỹ]+\s+){0,9}[a-zà-ỹ]+)", None),
    ):
        for match in re.finditer(keyword, text):
            tail = re.match(pattern, text[match.end():])
            if not tail:
                continue
            if convert is not None:
                value = convert(tail.group(1))
                if low <= value <= high:
                    return value
                continue
            tokens = tail.group(1).split()[:max_words]
            for size in range(len(tokens), 0, -1):
                value = reader(" ".join(tokens[:size]))
                if value is not None and low <= value <= high:
                    return value
    return None


def _numeric_date(text: str) -> dict:
    """A date written as separated numbers: ``6/5/1987``, ``6-5-1987``, ``6.5.1987``.

    Read day-first, which is the Vietnamese order and the order this form asks for. An English
    transcript is read month-first by :func:`_english_date` instead, so the two never collide.
    """
    match = re.search(
        r"(?:^|\s)(\d{1,2})\s*[/\-.]\s*(\d{1,2})\s*[/\-.]\s*((?:19|20)\d{2})(?:\s|$)", text)
    if not match:
        return {}
    return {
        "day": int(match.group(1)),
        "month": int(match.group(2)),
        "year": int(match.group(3)),
    }


def _english_date(text: str) -> dict:
    """Spoken English carries no field keywords — "May 6, 1987", never "day 6 ... year 1987"."""
    out: dict = {}
    numeric = re.search(
        r"(?:^|\s)(\d{1,2})\s*[/\-.]\s*(\d{1,2})\s*[/\-.]\s*((?:19|20)\d{2})(?:\s|$)", text)
    if numeric:
        return {"month": int(numeric.group(1)), "day": int(numeric.group(2)),
                "year": int(numeric.group(3))}
    month_idx = -1
    month_name = ""
    for name, value in _EN_MONTHS.items():
        idx = text.find(f" {name}")
        if idx != -1:
            out["month"] = value
            month_name = name
            month_idx = idx + 1
            break
    if month_name:
        after = re.match(r"\s+(\d{1,2})(?:\s|$)", text[month_idx + len(month_name):])
        if after and 1 <= int(after.group(1)) <= 31:
            out["day"] = int(after.group(1))
        else:
            before = re.search(r"(\d{1,2})\s+(?:of\s+)?$", text[:month_idx])
            if before and 1 <= int(before.group(1)) <= 31:
                out["day"] = int(before.group(1))
    year = re.search(r"(?:^|\s)((?:19|20)\d{2})(?:\s|$)", text)
    if year:
        out["year"] = int(year.group(1))
    return out


def _hour_minute(text: str) -> dict:
    """The birth time.

    In Vietnamese the hour is the number *before* "giờ" and the minutes the number after it
    ("10 giờ 30" = 10:30), which is the opposite of the keyword-first shape every other field uses.
    Reading it the other way round silently turns half past ten into half past thirty — so the
    number-first forms are tried first and the keyword-first form is only the fallback.
    """
    out: dict = {}
    clock = re.search(r"(?:^|\s)(\d{1,2})\s*[:h.]\s*([0-5]\d)(?:\s|$)", text)
    if clock:
        out["hour"] = int(clock.group(1))
        out["minute"] = int(clock.group(2))
        return out
    vi = re.search(r"(?:^|\s)(\d{1,2})\s*(?:giờ|gio|giơ)(?:\s*(\d{1,2})\s*(?:phút)?)?(?:\s|$)", text)
    if vi:
        out["hour"] = int(vi.group(1))
        if vi.group(2) is not None and 0 <= int(vi.group(2)) <= 59:
            out["minute"] = int(vi.group(2))
        return out
    en = re.search(r"(?:^|\s)(\d{1,2})\s*(?:o'?clock|hours?\b)", text)
    if en:
        out["hour"] = int(en.group(1))
        return out
    spelled = re.search(r"([a-zà-ỹ]+(?:\s+[a-zà-ỹ]+)?)\s+(?:giờ|o'?clock|hours?\b)", text)
    if spelled:
        value = _vi_number(spelled.group(1))
        if value is None:
            value = _en_number(spelled.group(1))
        if value is not None and 0 <= value <= 23:
            out["hour"] = value
            return out
    keyword = re.search(r"(?:giờ|hour|at)\s+(\d{1,2})(?:\s|$)", text)
    if keyword:
        out["hour"] = int(keyword.group(1))
    return out


def _meridiem(text: str, hour: int) -> int:
    """Apply "sáng/chiều/tối" (or am/pm) to a 12-hour clock reading."""
    afternoon = re.search(r"chiều|tối|đêm|khuya|(?:^|\s)pm(?:\s|$)|afternoon|evening|night", text)
    morning = re.search(r"sáng|(?:^|\s)am(?:\s|$)|morning", text)
    if afternoon and hour < 12:
        return hour + 12
    if morning and hour == 12:
        return 0
    return hour


def _gender(text: str) -> str | None:
    if re.search(r"(?:^|\s)(?:nữ|gái|con gái)(?:\s|$)", text) or re.search(
            r"(?:^|\s)(?:female|woman|girl)(?:\s|$)", text):
        return "nữ"
    if re.search(r"(?:^|\s)(?:nam|trai|con trai)(?:\s|$)", text) or re.search(
            r"(?:^|\s)(?:male|man|boy)(?:\s|$)", text):
        return "nam"
    return None


def _bare_triple(text: str) -> dict:
    """Three bare numbers in spoken order — "6 5 1987" — when no keyword was used at all.

    Only fires when exactly one 19xx/20xx year is present and two small numbers precede it, so a
    sentence that also mentions a clock time can never be read this way.
    """
    tokens = re.findall(r"(?:^|\s)(\d{1,4})(?=\s|$)", text)
    years = [t for t in tokens if len(t) == 4 and _MIN_YEAR <= int(t) <= _MAX_YEAR]
    if len(years) != 1:
        return {}
    index = tokens.index(years[0])
    if index < 2:
        return {}
    day, month = tokens[index - 2], tokens[index - 1]
    if len(day) > 2 or len(month) > 2:
        return {}
    return {"day": int(day), "month": int(month), "year": int(years[0])}


def _clean(fields: dict) -> dict:
    """Drop anything outside the form's own ranges rather than passing a value it will reject."""
    out: dict = {}
    limits = {
        "day": (1, 31),
        "month": (1, 12),
        "year": (_MIN_YEAR, _MAX_YEAR),
        "hour": (0, 23),
        "minute": (0, 59),
    }
    for key, (low, high) in limits.items():
        value = fields.get(key)
        if value is None:
            continue
        try:
            value = int(value)
        except (TypeError, ValueError):
            continue
        if low <= value <= high:
            out[key] = value
    gender = fields.get("gender")
    if gender in ("nam", "nữ"):
        out["gender"] = gender
    return out


def parse_rules(transcript: str, lang: str = "vi") -> dict:
    """Read what the rules can see. Never raises; an unreadable sentence gives ``{}``."""
    text = _norm(transcript)
    if not text.strip():
        return {}
    lang = "en" if str(lang).lower().startswith("en") else "vi"
    found: dict = {}

    # Day-first only for Vietnamese: the English branch reads the same shape month-first, and
    # running both would settle 5/6/1987 on whichever went first rather than on the language.
    if lang != "en":
        found.update(_numeric_date(text))
    if lang == "en":
        for key, value in _english_date(text).items():
            found.setdefault(key, value)

    # (keyword, low, high, max words a spoken value of this field can occupy)
    for key, keyword, low, high, span in (
        ("day", _DAY_KW, 1, 31, 3),
        ("month", _MONTH_KW, 1, 12, 2),
        ("year", _YEAR_KW, _MIN_YEAR, _MAX_YEAR, 8),
    ):
        if key in found:
            continue
        value = _after_keyword(text, keyword, lang, low, high, span)
        if value is not None:
            found[key] = value

    if not {"day", "month", "year"} <= set(found):
        for key, value in _bare_triple(text).items():
            found.setdefault(key, value)

    time = _hour_minute(text)
    if "hour" in time:
        time["hour"] = _meridiem(text, time["hour"]) % 24
    for key, value in time.items():
        found.setdefault(key, value)

    gender = _gender(text)
    if gender:
        found.setdefault("gender", gender)

    return _clean(found)


def parse(transcript: str, lang: str = "vi", use_model: bool = True) -> dict:
    """Parse a spoken sentence into birth fields.

    Returns ``{"fields": {...}, "source": "rules"|"rules+llm"|"llm"|"none", "complete": bool}``.
    ``complete`` means ngày, tháng **and** năm were all found — the three the form cannot cast a
    chart without.

    The model is consulted only for what the rules missed, and only when it is configured. Its
    answer can never overwrite a rule hit: a regex that matched "tháng 5" saw the words, while a
    model that says 5 inferred them, and when the two disagree the one that saw the words is right.
    """
    fields = parse_rules(transcript, lang)
    source = "rules" if fields else "none"
    complete = {"day", "month", "year"} <= set(fields)

    if complete or not use_model:
        return {"fields": fields, "source": source, "complete": complete}

    from . import llm  # noqa: PLC0415 — imported late so this module stays usable without it

    if not llm.is_enabled():
        return {"fields": fields, "source": source, "complete": complete}

    try:
        guessed = llm.parse_birth_speech(transcript, lang)
    except llm.LLMError as exc:
        # A model that cannot answer must cost the reader nothing beyond the fields the rules
        # already found — this is a gap-filler, not the parser.
        _log.info("fate_reader: birth speech model pass failed: %s", exc)
        return {"fields": fields, "source": source, "complete": complete}

    merged = dict(_clean(guessed))
    merged.update(fields)  # rules win on every key they set
    added = set(merged) - set(fields)
    if added:
        source = "rules+llm" if fields else "llm"
    return {
        "fields": merged,
        "source": source,
        "complete": {"day", "month", "year"} <= set(merged),
    }
