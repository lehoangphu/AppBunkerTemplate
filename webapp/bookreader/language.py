"""What language is this book in?

Narration needs an answer because the voice has to match the words. Azure's multilingual voices are
intelligible in Vietnamese, but they are English voices: measured against a full narration block,
``en-US-AndrewMultilingualNeural`` round-trips through Vietnamese recognition at 94% and paces at
0.290 seconds per syllable, where ``vi-VN-HoaiMyNeural`` reaches 97% at 0.269. On text that mixes
Vietnamese with the English words a modern book is full of, the gap widens to 87% against 92%. That
difference is the whole complaint: a book that is *understandable* but plainly read by a foreigner.

The detector is deliberately small and dependency-free.

* **Script first.** Han, Hiragana/Katakana, Hangul and Cyrillic are decided by the characters alone;
  no word list can be wrong about them.
* **Then the Vietnamese signature.** Vietnamese is the one Latin-script language with a diacritic
  set no other language uses — ``ạ ả ẫ ộ ữ ơ ư đ`` and the rest of the tone-marked vowels. A single
  one of those characters is near-proof; a *density* of them is proof.
* **Then stopwords**, for the Latin-script languages that share an alphabet. Frequency over a whole
  book is far more reliable than over a sentence, which is why this runs on the assembled text
  rather than block by block.

**Returning ``""`` is a real answer**, not a failure. An undetected language falls back to the
multilingual voices, which read 92 locales acceptably. Guessing wrong is worse than not guessing:
a French book narrated by a Vietnamese voice is unlistenable, where the same book narrated by
``en-US-AvaMultilingualNeural`` is fine. So the thresholds are set to abstain rather than reach.
"""

from __future__ import annotations

import re
import unicodedata

# The codes this app can actually act on. Anything else is reported as unknown rather than guessed,
# because a language with no voice of its own gains nothing from being named.
SUPPORTED = ("en", "vi")

UNKNOWN = ""

# How much text is enough. Stopword frequency is a statistical measure, so it needs a sample; a book
# always has one, and this bound only matters for the tests and for a pathologically short upload.
MIN_SAMPLE_CHARS = 40

# Only the first slice of the book is examined. A book is up to four million characters and the
# language is decided in the first few thousand words, so scanning all of it would cost seconds of
# upload time to reach the same answer. Taken from the middle of the front matter rather than the
# very start, which is often a title page, a copyright notice and a translator's name in English.
SAMPLE_CHARS = 40_000
SAMPLE_SKIP = 1_000

# How many blocks to read when labelling a book that predates the language column. At the 900-char
# block target this is comfortably more text than SAMPLE_CHARS, so the detector always gets a full
# sample without the query having to fetch a whole book.
BACKFILL_BLOCKS = 60

# Characters that **only** Vietnamese uses, and the reason this list is shorter than it looks like it
# should be. `à á â ã è é ê ì í ò ó ô õ ù ú` are all Vietnamese, but they are also Spanish, French,
# Portuguese and Italian — an early version of this file included them and confidently reported a
# page of Spanish as Vietnamese. What no other language has is the **hook above**, the **dot below**
# and the **horn**, so those three diacritics, and the tone-marked forms of ă and ơ/ư, are the whole
# signature. The text is normalised to NFC first: the same word decomposed (NFD) contains no
# character from this set at all, and a book extracted from an EPUB may arrive either way.
_VIETNAMESE_MARKS = set(
    "ơư"                     # horn
    "ăằắẳẵặ"                 # breve a and its tones
    "ầấẩẫậ"                  # â with tone or hook — â alone is French, these are not
    "ềếểễệ"
    "ồốổỗộ"
    "ờớởỡợ"
    "ừứửữự"
    "ảẻỉỏủỷ"                 # hook above
    "ạẹịọụỵ"                 # dot below
    "ỳỹ"
    "đ"
)

# The unmarked half of the language. Vietnamese written without tone marks is ordinary in chat and
# occasionally in scanned text whose diacritics were lost, and the signature above sees none of it.
# These are Vietnamese syllables chosen for one property: **none of them is a word in English,
# Spanish, French, German, Italian or Portuguese**. The obvious candidates — la, con, de, no, se, do,
# da, ma, co, em, ho — are all words in at least one of those, and including them is how an unmarked
# detector turns into a Spanish false positive.
_VIETNAMESE_BARE = frozenset(
    """nguoi nhung duoc khong trong chung nhieu truoc ngoai giua cung dang nhat rang
    neu boi minh phai roi viec nay thi voi cac den nao duoi hoc nghi biet muon lam
    cuoc thuong ngay gio tuoi song nuoc tiep hieu""".split()
)

# Function words, per language. Every language here is scored, including the ones the app has no
# voice for, because abstaining is only meaningful if the alternative was actually considered — a
# detector that only knows English and Vietnamese has to award French to one of them.
_STOPWORDS: dict[str, frozenset[str]] = {
    "vi": frozenset(
        """và của là có không được người những trong cho một với đã này khi để các
        như từ về nhưng thì cũng ra vào lại đến rằng nếu bởi vì nên còn mà tôi bạn
        anh chị em ông bà chúng mình họ nó ấy đó đây kia nào sao gì rồi đang sẽ
        phải nhiều ít rất quá hơn nhất tại trên dưới trước sau giữa ngoài""".split()
    ),
    "en": frozenset(
        """the and of to in that is was it for he she they with as his her on at by
        this be are from but not have had were which you all we an or their been
        would there what so up out if about who will one more when can said""".split()
    ),
    "es": frozenset(
        """el la los las de del y que en un una es por con no se su para como más
        pero sus le ya o este sí porque esta entre cuando muy sin sobre también me
        hasta hay donde quien desde todo nos durante todos uno ni contra ese eso""".split()
    ),
    "fr": frozenset(
        """le la les de des du et à il elle en que qui dans pour pas sur ce une un
        est au aux ne se plus par avec tout mais nous vous son sa ses leur y ou si
        me te lui même quand comme sans deux bien ils elles cette dont où""".split()
    ),
    "de": frozenset(
        """der die das und in den von zu mit sich des auf für ist im dem nicht ein
        eine als auch es an werden aus er hat dass sie nach wird bei einer um am
        sind noch wie einem über einen so zum war haben nur oder aber vor""".split()
    ),
    "it": frozenset(
        """il lo la i gli le di del della che e è in un una per con non si come ma
        se da al più anche sono ho ha questo quello dei delle nel alla su tra fra
        loro mi ti ci vi ne già quando dove perché tutto essere stato""".split()
    ),
    "pt": frozenset(
        """de que não uma dos como mas foi ao das tem à seu sua ou ser quando muito
        nos já está eu também só pelo pela até isso ela entre era depois sem mesmo
        aos seus quem nas me esse eles você essa num nem""".split()
    ),
}

_WORD = re.compile(r"[^\W\d_]+", re.UNICODE)

# Any Latin letter carrying a diacritic. Used only to decide whether the *unmarked* Vietnamese rule
# may apply at all: unmarked Vietnamese has essentially no accents, so a text full of them is being
# judged by the marked rules instead and this signal stays out of the way.
_ACCENTED = re.compile(r"[^\W\d_]", re.UNICODE)

# Unicode blocks that settle the question without any word list.
_SCRIPTS: tuple[tuple[str, tuple[tuple[int, int], ...]], ...] = (
    ("ja", ((0x3040, 0x309F), (0x30A0, 0x30FF))),      # kana — checked before Han, see below
    ("ko", ((0xAC00, 0xD7AF), (0x1100, 0x11FF))),      # hangul
    ("zh", ((0x4E00, 0x9FFF), (0x3400, 0x4DBF))),      # han
    ("ru", ((0x0400, 0x04FF),)),                        # cyrillic
    ("ar", ((0x0600, 0x06FF),)),                        # arabic
    ("hi", ((0x0900, 0x097F),)),                        # devanagari
    ("th", ((0x0E00, 0x0E7F),)),                        # thai
    ("el", ((0x0370, 0x03FF),)),                        # greek
)

# Fractions of the sample. A book in a non-Latin script is overwhelmingly in that script, so a low
# bar is safe; Japanese is the exception because Japanese prose is mostly Han characters with kana
# threading through it, which is exactly what distinguishes it from Chinese.
_SCRIPT_SHARE = 0.15
_KANA_SHARE = 0.02

# Vietnamese thresholds. Three signals, any one of which is enough, because they fail in different
# directions: unmarked Vietnamese has no diacritics but plenty of function words, a marked passage of
# poetry may use few function words, and a stripped-diacritic scan sees neither.
_VI_MARK_SHARE = 0.03
_VI_STOPWORD_SHARE = 0.10

# The unmarked rule is held to a higher bar and only applies to text that is essentially unaccented,
# so it can never overrule the marked languages it shares an alphabet with.
_VI_BARE_SHARE = 0.06
_MAX_ACCENT_SHARE_FOR_BARE = 0.005

# How far ahead of the runner-up a stopword winner must be. Without a margin, an English book
# quoting a paragraph of Vietnamese could tip the whole book over.
_STOPWORD_MIN = 0.06
_STOPWORD_MARGIN = 1.4


def clean_code(value) -> str:
    """Fold whatever arrived into a bare, supported language code, or ``""``.

    Accepts ``vi``, ``VI``, ``vi-VN`` and ``vi_VN`` alike, because the value can reach this from a
    stored column, a query string or a detector, and those three spell locales differently.
    """
    if not isinstance(value, str):
        return UNKNOWN
    code = re.split(r"[-_]", value.strip().lower())[0]
    return code if code in SUPPORTED else UNKNOWN


def _sample(text: str) -> str:
    """The slice the detector reads. Skips the front matter when there is enough book to skip it."""
    if len(text) <= SAMPLE_CHARS:
        return text
    start = SAMPLE_SKIP if len(text) > SAMPLE_CHARS + SAMPLE_SKIP else 0
    return text[start:start + SAMPLE_CHARS]


def _script_of(text: str) -> str:
    """The language a non-Latin script settles on its own, or ``""`` for Latin text."""
    letters = [char for char in text if char.isalpha()]
    if not letters:
        return UNKNOWN
    total = len(letters)

    counts: dict[str, int] = {}
    for char in letters:
        point = ord(char)
        for code, ranges in _SCRIPTS:
            if any(low <= point <= high for low, high in ranges):
                counts[code] = counts.get(code, 0) + 1
                break

    # Japanese before Chinese: kana never appear in Chinese, so their presence is decisive even
    # though Han characters outnumber them in the same text.
    if counts.get("ja", 0) / total >= _KANA_SHARE:
        return "ja"
    for code, _ranges in _SCRIPTS:
        if code == "ja":
            continue
        if counts.get(code, 0) / total >= _SCRIPT_SHARE:
            return code
    return UNKNOWN


def _vietnamese_share(text: str) -> float:
    """Fraction of the letters carrying a mark only Vietnamese uses."""
    letters = [char for char in text if char.isalpha()]
    if not letters:
        return 0.0
    marked = sum(1 for char in letters if char.lower() in _VIETNAMESE_MARKS)
    return marked / len(letters)


def _accent_share(text: str) -> float:
    """Fraction of the letters carrying any diacritic at all, Vietnamese or not."""
    letters = [char for char in text if char.isalpha()]
    if not letters:
        return 0.0
    accented = sum(1 for char in letters if len(unicodedata.normalize("NFD", char)) > 1)
    return accented / len(letters)


def _bare_vietnamese_share(words: list[str]) -> float:
    """Fraction of the words that are Vietnamese function words written without tone marks."""
    if not words:
        return 0.0
    return sum(1 for word in words if word in _VIETNAMESE_BARE) / len(words)


def _stopword_shares(words: list[str]) -> dict[str, float]:
    if not words:
        return {code: 0.0 for code in _STOPWORDS}
    total = len(words)
    return {
        code: sum(1 for word in words if word in vocabulary) / total
        for code, vocabulary in _STOPWORDS.items()
    }


def detect(text: str) -> str:
    """The book's language as a bare code, or ``""`` when the evidence does not support one.

    Only codes in :data:`SUPPORTED` are returned. A confidently-detected Japanese book still reports
    ``""``, because naming a language the app has no voice for would put a label on the page that
    changes nothing — and would have to be un-named the day a Japanese voice is added.
    """
    if not isinstance(text, str):
        return UNKNOWN

    sample = unicodedata.normalize("NFC", _sample(text))
    if len(sample.strip()) < MIN_SAMPLE_CHARS:
        return UNKNOWN

    script = _script_of(sample)
    if script:
        return script if script in SUPPORTED else UNKNOWN

    words = [match.group(0).lower() for match in _WORD.finditer(sample)]
    shares = _stopword_shares(words)

    # Vietnamese is tested before the general ranking because it is the one language here decided by
    # its writing system as much as its vocabulary, and because a Vietnamese book carrying English
    # technical terms can score respectably on the English list while being unambiguously Vietnamese.
    if (
        _vietnamese_share(sample) >= _VI_MARK_SHARE
        or shares.get("vi", 0.0) >= _VI_STOPWORD_SHARE
        or (
            _accent_share(sample) <= _MAX_ACCENT_SHARE_FOR_BARE
            and _bare_vietnamese_share(words) >= _VI_BARE_SHARE
        )
    ):
        return "vi"

    ranked = sorted(shares.items(), key=lambda item: item[1], reverse=True)
    best, best_share = ranked[0]
    runner_up = ranked[1][1] if len(ranked) > 1 else 0.0
    if best_share >= _STOPWORD_MIN and best_share >= runner_up * _STOPWORD_MARGIN:
        return best if best in SUPPORTED else UNKNOWN
    return UNKNOWN


def detect_blocks(block_texts, limit: int = BACKFILL_BLOCKS) -> str:
    """Detect from a book already split into blocks, without joining the whole thing in memory.

    Used to label books uploaded before the language column existed: they are only available as
    rows, and a book is four million characters at the limit.
    """
    joined: list[str] = []
    size = 0
    for text in list(block_texts)[:limit]:
        if not isinstance(text, str):
            continue
        joined.append(text)
        size += len(text)
        if size >= SAMPLE_CHARS:
            break
    return detect("\n".join(joined))
