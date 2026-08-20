"""Level 1–2 user-copy policy for ``USER_READING_MODE`` — what a reading may say, and where.

The UX architecture is settled and is not what this module is about. Level 1 is the overview, level 2
is the reading, level 3 is the technical evidence, and the question this module answers is the one
left over:

    a sentence explaining **how the engine works** belongs in level 3 by default.

Why this is a module and not a rewrite
======================================

The first version of the reading was correct and read like an audit. Every card opened with *"Sự
nghiệp được đọc từ cung Mệnh, Quan Lộc và Nô Bộc (cùng 2 cung nữa), dựa trên 55 dữ kiện đã duyệt"* —
true, traceable, and an explanation of the pipeline rather than a reading of the chart. The engine's
own approved layer-B prose has the same shape, and it is worth seeing why, because it is not a
defect:

    "Mục này đọc Mệnh và Quan Lộc, … để nói về cách làm việc, môi trường nghề nghiệp, trách nhiệm
     và nguồn lực cộng tác. Không có quy tắc có nguồn nào cho phép suy từ một sao ra một nghề cụ
     thể, nên mục này không gọi tên nghề."

Two sentences: the first is a reading, the second is a statement about the ruleset. The line was
written for a document whose reader is an auditor, and for that reader both sentences belong
together. For a normal reader the second one belongs one level down.

So the fix is **not** to rewrite the engine's prose, and it is emphatically not to run it through a
model. It is to **classify it a sentence at a time** and route each sentence to the level that wants
it. Nothing is deleted — every sentence this module moves is carried into the level-3 evidence block,
which is why :func:`partition` returns both halves rather than filtering one away.

What the lint is for, and what it must not do
=============================================

:func:`lint` is the check that the routing actually happened. It is deliberately a **detector, not a
sanitiser**: it reports, it never edits, and a hit is a finding to be classified rather than a string
to be stripped. Three classifications, and the third is why the allowlist below exists:

``USER_RELEVANT``
    A marker fired inside copy that is *supposed* to say this. §9 asks for the fact-only situation to
    be explained **once**, near the beginning, in the reader's own language — and that sentence
    necessarily contains the words the lint looks for. Suppressing the marker there would make the
    lint lie; classifying the sentence is honest and keeps the count meaningful.

``MOVE_TO_LEVEL_3``
    Methodology in a level-1 or level-2 slot. This is the failure the lint exists to catch.

``FALSE_POSITIVE``
    A marker that matched a substring of ordinary Vietnamese.

The single most important negative requirement is that **Tử Vi vocabulary is not engineering
vocabulary**. Mệnh, Thân, Phúc Đức, Quan Lộc, Tài Bạch, Tứ Hóa, Tuần, Triệt, đại vận and lưu niên are
the subject matter; a lint that removed them would produce a reading about nothing. :data:`DOMAIN_TERMS`
records that in a form the tests can assert, and every marker below is written so that it cannot fire
on a bare domain term — ``lớp lưu niên`` is engine framing, ``lưu niên`` on its own is the thing being
read.
"""

from __future__ import annotations

import re

#: The three routing verdicts a lint hit can carry (§17).
USER_RELEVANT = "USER_RELEVANT"
MOVE_TO_LEVEL_3 = "MOVE_TO_LEVEL_3"
FALSE_POSITIVE = "FALSE_POSITIVE"

#: §18 — Tử Vi concepts. Never flagged, never removed, never "translated" into plainer words. Held as
#: data so a test can assert the guarantee rather than trusting the regexes to have been written
#: carefully.
DOMAIN_TERMS: tuple[str, ...] = (
    "Mệnh", "Thân", "Phúc Đức", "Quan Lộc", "Tài Bạch", "Thiên Di", "Nô Bộc", "Điền Trạch",
    "Tật Ách", "Huynh Đệ", "Tử Tức", "Phu Thê", "Phụ Mẫu", "Tứ Hóa", "Tuần", "Triệt",
    "đại vận", "lưu niên", "tam hợp", "xung chiếu", "giáp cung", "tam phương tứ chính",
    "Âm Dương", "Cục", "Bát Tự", "Tràng Sinh", "vô chính diệu",
)


def _marker(marker_id: str, pattern: str) -> tuple[str, re.Pattern[str]]:
    return marker_id, re.compile(pattern, re.IGNORECASE)


#: §17 — the methodology detector.
#:
#: Every entry names an *implementation* concept: how many facts were admitted, which selection frame
#: chose them, which layer they sit on, whether a rule exists to combine them. None of them names an
#: astrological one. The ordering is only for stable reporting; a sentence may fire several.
#:
#: ``ruleset-status`` deserves a note, because it is the highest-volume hit and the least obviously
#: wrong. "Bộ quy tắc hiện chưa có quy tắc có nguồn cho X" is *true*, and saying it is how this
#: product stays honest — §7 forbids papering over a doctrine gap with softer wording. But saying it
#: in every one of fourteen sections turns an honest disclosure into background noise that nobody
#: reads. §9's answer is to say it **once** at the top and mark the affected sections with a short
#: status; the sentence itself keeps its full form in level 3.
METHODOLOGY_MARKERS: tuple[tuple[str, re.Pattern[str]], ...] = (
    _marker("approved-fact-count", r"\d+\s*dữ kiện"),
    _marker("approved-fact-set", r"dữ kiện đã duyệt|tập dữ kiện|dựa trên các dữ kiện"),
    _marker("truncation-count", r"cùng\s+\d+\s+[^)]{0,24}\bnữa\b"),
    _marker("context-group", r"nhóm bối cảnh"),
    _marker("dependency-frame", r"khung phụ thuộc"),
    _marker("layer-mechanics", r"\blớp\s+(?:nguyên cục|đại vận|lưu niên|A|B|C|D)\b"
                               r"|\b(?:ba|hai)\s+lớp\b|\bcác lớp\b"),
    _marker("ruleset-status", r"bộ quy tắc hiện|quy tắc có nguồn|quy tắc tổng hợp có tên"
                              r"|chưa có quy tắc|khóa nguồn|đã cấp phép|chưa đủ cơ sở để nêu"),
    _marker("engine-terms", r"\b(?:engine|layer|rule|claim|source|snapshot|provenance|"
                            r"ruleset|payload|schema|modifier|synthesis|phase)\b"),
    _marker("appendix-pointer", r"phụ lục|nêu đầy đủ ở lớp"),
    _marker("technical-proposition", r"mệnh đề kỹ thuật|kết luận kỹ thuật"),
    _marker("brightness-table", r"bảng độ sáng đang dùng"),
    #: A section narrating its own selection method. "Mục này đọc Mệnh và Quan Lộc, có tham chiếu
    #: Tài Bạch, Thiên Di và Nô Bộc…" survived the first pass because it reads like orientation, and
    #: it is the single most repeated methodology sentence left in the reading — thirteen of them per
    #: chart, one at the top of nearly every level-2 topic. It answers "which palaces did the engine
    #: pick, and why is this section allowed to exist", which §2 puts at level 3 by default.
    #:
    #: Nothing is lost by moving it: the reading already opens with "Trên lá số của bạn, phần này
    #: nổi rõ ở trục Mệnh – Quan Lộc – Nô Bộc", which tells the reader the same thing about their own
    #: chart instead of about the section.
    #:
    #: Deliberately narrow. ``mục này không`` is **not** matched, because the sentence it would catch
    #: is "Đây KHÔNG phải chẩn đoán y khoa: mục này không gọi tên bệnh, không dự đoán tuổi thọ…" — a
    #: safety boundary §8 wants in front of the reader, not an explanation of the engine.
    _marker("section-self-description", r"mục này đọc|mới dừng ở|chỉ dừng ở"),
)

#: Anything that *counts* facts or palaces. §21 targets zero of these in levels 1 and 2, and it is
#: tracked separately from the general methodology count because it is the single most visible tell:
#: a reading does not tell you how many rows it read.
FACT_COUNT_MARKERS: frozenset[str] = frozenset({
    "approved-fact-count", "approved-fact-set", "truncation-count",
})

#: A raw technical list — a semicolon-run of chart rows, which is what the engine's own plain summary
#: is. Tracked by §21 and never shown above level 3.
_TECHNICAL_LIST = re.compile(r"(?:;[^;]{4,}){2,}")

#: §9 — the copy that is *allowed* to speak about the ruleset, because explaining the fact-only
#: situation once is the whole point of it. Matched on a normalised prefix so a trailing clause or a
#: full stop cannot silently drop a sentence out of the allowlist.
CENTRAL_NOTICES: tuple[str, ...] = (
    "Fate Reader chỉ đưa ra những kết luận có đủ cơ sở trong bộ quy tắc hiện tại",
    "Đang đọc ở mức cấu trúc",
    # The old "Bát Tự được xem song song trong phần này" is gone from the product (§32): there is a
    # real Bát Tự reading now, so the sentence it replaced would be describing a parallelism the
    # reader can no longer see. Its successor points at that reading instead.
    "Bản luận Bát Tự riêng nằm ở mục Bát Tự",
)


def _normalise(text: str) -> str:
    return " ".join((text or "").split())


def sentences(text: str) -> list[str]:
    """Split approved prose into sentences without inventing punctuation or reflowing meaning.

    The 24-character floor is what keeps ``2019–2028.`` and ``33–42 tuổi.`` from being torn off as
    sentences of their own; it is the same rule the reading model has always used to slice prose, and
    it is here so the classifier and the composer agree on where a sentence ends. Two different
    splitters would let a sentence be *routed* as one unit and *rendered* as two.
    """
    out: list[str] = []
    buf = ""
    for ch in text or "":
        buf += ch
        if ch in ".!?" and len(buf.strip()) > 24:
            out.append(buf.strip())
            buf = ""
    if buf.strip():
        out.append(buf.strip())
    return out


def is_central_notice(text: str) -> bool:
    """Is this one of §9's sentences that is allowed to name the ruleset?"""
    norm = _normalise(text)
    return any(norm.startswith(prefix) for prefix in CENTRAL_NOTICES)


def markers(text: str) -> list[str]:
    """Every methodology marker present in ``text``, in table order. Empty is the passing state."""
    norm = _normalise(text)
    return [marker_id for marker_id, pattern in METHODOLOGY_MARKERS if pattern.search(norm)]


def is_technical_list(text: str) -> bool:
    """Three or more semicolon-separated chart rows — the engine's plain summary shape."""
    return bool(_TECHNICAL_LIST.search(_normalise(text)))


def classify(text: str) -> tuple[str, list[str]]:
    """``(classification, markers)`` for one sentence or short block.

    A sentence with no marker and no technical list is not reported at all — the empty marker list
    with :data:`USER_RELEVANT` is the "nothing to see" answer, and callers use the marker list rather
    than the verdict to decide whether to record a finding.
    """
    hits = markers(text)
    if is_technical_list(text):
        hits = hits + ["technical-list"]
    if not hits:
        return USER_RELEVANT, []
    if is_central_notice(text):
        return USER_RELEVANT, hits
    return MOVE_TO_LEVEL_3, hits


def is_user_facing(text: str) -> bool:
    """May this sentence stand in level 1 or level 2 as it is?"""
    verdict, _ = classify(text)
    return verdict == USER_RELEVANT


def partition(lines) -> tuple[list[str], list[str]]:
    """Split approved prose into ``(user_facing, method_only)``, one sentence at a time.

    Sentence granularity is the whole point. The engine writes *"<what this section reads>. <what the
    ruleset cannot yet conclude>."* as a single line, so a line-level filter has to choose between
    losing a good opening sentence and keeping a methodology one — and both choices are wrong. This
    keeps the first and moves the second, which is why §4 can say "do not delete the underlying
    information" and mean it: the caller puts ``method_only`` into the level-3 block verbatim.
    """
    user: list[str] = []
    method: list[str] = []
    for line in lines or ():
        for sentence in sentences(line):
            (user if is_user_facing(sentence) else method).append(sentence)
    return user, method


def lint(entries) -> list[dict]:
    """Run the level 1–2 lint over ``(level, field, text)`` triples.

    Returns one record per hit, each already classified, so the caller writes a report rather than
    deciding policy. §17's acceptance condition — *expected unexplained hits = 0* — is
    ``[h for h in lint(...) if h["classification"] == MOVE_TO_LEVEL_3] == []``.
    """
    out: list[dict] = []
    for level, field, text in entries:
        if not text:
            continue
        verdict, hits = classify(text)
        if not hits:
            continue
        out.append({
            "level": level,
            "field": field,
            "text": _normalise(text)[:300],
            "markers": hits,
            "classification": verdict,
            "factCount": bool(FACT_COUNT_MARKERS.intersection(hits)),
        })
    return out


def domain_terms_intact(text: str) -> list[str]:
    """Which §18 domain terms appear in ``text``. Used to prove the lint never removed one."""
    return [term for term in DOMAIN_TERMS if term in (text or "")]


# --- Generic coaching -------------------------------------------------------------------------------
#
# The methodology lint above asks "is this sentence about the engine?". This second one asks a
# different question that the first cannot see at all: **"could this sentence have been written
# without reading the chart?"**
#
# The failure it catches is not an untrue sentence. *"Đặt nhịp nghỉ vào lịch trước khi cần đến nó"*
# is sound advice, it passed every methodology marker, and it was shipped under **Có thể làm gì** on
# every card whose chart happened to declare an energy-management dimension. It is also advice a
# wellness leaflet gives, which means a reader who met it learned nothing about themselves — and a
# reading made of such sentences is indistinguishable from a horoscope, which is exactly what §28's
# genericness test is looking for.
#
# Two separate checks, because "generic" has two shapes:
#
# ``is_descriptive``
#     Structural. A reading **describes**; a leaflet **instructs**. An instruction is recognised by
#     its opening verb, so this is a cheap and total test rather than a judgement.
# ``coaching_lint``
#     Lexical. The named phrases §22 lists, wherever they appear.
#
# Neither is a prohibition. §22 is explicit that a coaching phrase is allowed **when it traces to a
# concrete approved interpretation dimension** — so both report, and the caller decides. What is
# forbidden is an *unanchored* one, and that is a property of provenance rather than of wording,
# which is why it cannot be decided in here.

#: Verbs that open an instruction. Matched at the start of a sentence, and at the start of the clause
#: after a leading *conditional or temporal* adverbial ("Mỗi lần đổi hướng, **giữ** lại một thứ…"),
#: which is where half of the old advice table hid its imperative.
#:
#: The adverbial list is closed rather than "anything before the first comma", because a general
#: strip turns the conjunction *nên* ("…, nên bạn hay bị hiểu chậm") into the imperative *nên*
#: ("Nên chọn…") and refuses a plainly descriptive sentence. Only openers that can actually front an
#: imperative are stripped.
#:
#: The list is blunt on purpose, and it costs the same thing :data:`FORBIDDEN_SUBJECTS` costs: a
#: descriptive sentence that happens to open with *Tính* or *Làm* is refused and has to be reworded.
#: That is one rewording at authoring time, against the alternative of a matcher subtle enough to be
#: talked around at review time.
IMPERATIVE_OPENERS: tuple[str, ...] = (
    "hãy", "đừng", "nên", "chớ", "thử", "tránh", "ưu tiên", "chọn", "dùng", "giữ", "đặt", "biến",
    "xử lý", "tận dụng", "nói rõ", "biết", "chú ý", "làm", "lập", "cân bằng", "bắt đầu", "ghi",
    "học", "rèn", "hạn chế", "duy trì", "xác định", "tập", "dành", "tạo", "xây", "tìm", "kiểm",
    "chia", "cắt", "tính", "để ý", "nhớ", "quản lý", "sắp xếp",
)

_LEADING_CLAUSE = re.compile(
    r"^(?:khi|mỗi khi|mỗi lần|nếu|trong|sau khi|trước khi|với|ở|lúc)\b[^,]{0,40},\s*",
    re.IGNORECASE)
_FIRST_WORDS = re.compile(r"^([\wÀ-ỹ]+(?:\s+[\wÀ-ỹ]+)?)", re.UNICODE)

#: §22's named patterns. Each is advice a reader could be given without a chart in front of them.
GENERIC_COACHING_MARKERS: tuple[tuple[str, re.Pattern[str]], ...] = (
    _marker("rest", r"hãy nghỉ ngơi|nghỉ ngơi (?:đầy đủ|hợp lý|điều độ)|nhịp nghỉ|nạp lại năng lượng"),
    _marker("planning", r"lập kế hoạch|lên kế hoạch|đặt mục tiêu|xác định mục tiêu"),
    _marker("time-management", r"quản lý thời gian|sắp xếp thời gian|phân bổ thời gian"),
    _marker("work-life-balance", r"cân bằng công việc và cuộc sống|cân bằng cuộc sống"),
    _marker("confidence", r"tự tin hơn|tin vào bản thân|yêu bản thân"),
    _marker("self-care", r"đừng ép bản thân|chăm sóc bản thân|lắng nghe cơ thể|đừng quá khắt khe"),
    _marker("positivity", r"suy nghĩ tích cực|giữ thái độ tích cực|lạc quan hơn"),
    _marker("communication", r"lắng nghe nhiều hơn|cởi mở hơn|giao tiếp nhiều hơn"),
    _marker("discipline", r"kỷ luật bản thân|rèn luyện thói quen|duy trì thói quen"),
)


def is_descriptive(text: str) -> bool:
    """Does this sentence describe rather than instruct? §10's test for **Trong thực tế**."""
    norm = _normalise(text)
    if not norm:
        return True
    for candidate in (norm, _LEADING_CLAUSE.sub("", norm)):
        match = _FIRST_WORDS.match(candidate)
        if not match:
            continue
        head = match.group(1).lower()
        first = head.split(" ")[0]
        if first in IMPERATIVE_OPENERS or head in IMPERATIVE_OPENERS:
            return False
    return True


def coaching_markers(text: str) -> list[str]:
    """Every §22 generic-coaching pattern present in ``text``, in table order."""
    norm = _normalise(text)
    return [marker_id for marker_id, pattern in GENERIC_COACHING_MARKERS if pattern.search(norm)]


def coaching_lint(entries) -> list[dict]:
    """Run §22's lint over ``(level, field, text, dimensions)`` quadruples.

    ``dimensions`` is what makes a finding decidable: a coaching phrase carried by copy that a
    declared interpretation dimension produced is **anchored** and allowed; the same phrase with no
    dimension behind it is the thing §22 asks to remove. An entry may also be a plain triple, in
    which case it is treated as unanchored — the safe reading, because "nobody recorded a dimension"
    and "there is no dimension" fail the same way.
    """
    out: list[dict] = []
    for entry in entries or ():
        level, field, text = entry[0], entry[1], entry[2]
        dims = list(entry[3]) if len(entry) > 3 and entry[3] else []
        if not text:
            continue
        hits = coaching_markers(text)
        prescriptive = not is_descriptive(text)
        if not hits and not prescriptive:
            continue
        out.append({
            "level": level,
            "field": field,
            "text": _normalise(text)[:300],
            "markers": hits,
            "prescriptive": prescriptive,
            "dimensions": dims,
            "anchored": bool(dims),
        })
    return out


# --- NÓI GỌN screening ------------------------------------------------------------------------------
#
# §11 makes Nói gọn the clearest conclusion in the section and then lists, in as many words, what it
# may not be: a palace name explaining the topic's scope, a raw star name, a technical state, a fact
# count, or methodology. That list is a screen rather than a style note, because the block is built
# by *choosing among approved one-liners* — and the approved set contains the TRẠNG THÁI labels too.
# On the product fixture the career card's third bullet was literally *"Cung Quan Lộc — sự nghiệp,
# công việc và vai trò xã hội."*: the plainest block on the card answering "what should I remember?"
# with the definition of a palace.

_PALACE_NAMES: tuple[str, ...] = (
    "Mệnh", "Phụ Mẫu", "Phúc Đức", "Điền Trạch", "Quan Lộc", "Nô Bộc", "Thiên Di", "Tật Ách",
    "Tài Bạch", "Tử Tức", "Phu Thê", "Huynh Đệ",
)

#: A label line: *"Cung X — …"*, *"Sao Y — …"*. The em dash is the tell — it is how the registry
#: writes a TRẠNG THÁI, and a state label is never a takeaway.
_LABEL_LINE = re.compile(r"^\s*(?:Cung|Sao)\b|^\s*([\wÀ-ỹ ]{2,18})\s+—", re.UNICODE)

#: Technical states and raw star vocabulary, both named by §11.
#:
#: ``sao`` is matched only in a star-naming context. A bare ``\bsao\b`` also fires on *vì sao*, *làm
#: sao* and *ra sao*, which refused two perfectly ordinary approved lines — the kind of quiet
#: over-rejection that makes a screen look like it is working while it removes content.
_TECHNICAL_STATE = re.compile(
    r"các sao|của sao|chính sao|sao mượn|sao an|sao ở|sao thủ"
    r"|\bMiếu\b|\bVượng\b|\bĐắc\b|\bHãm\b|\bTuần\b|\bTriệt\b|vô chính diệu"
    r"|Tràng Sinh|Tứ Hóa|Hóa (?:Lộc|Quyền|Khoa|Kỵ)|cung (?:này|đang xét)|độ sáng",
    re.IGNORECASE,
)


def noi_gon_problems(text: str) -> list[str]:
    """Why this line may not stand in Nói gọn. Empty means it may."""
    norm = _normalise(text)
    if not norm:
        return ["empty"]
    problems: list[str] = []
    match = _LABEL_LINE.match(norm)
    if match and (norm.startswith("Cung") or norm.startswith("Sao")
                  or (match.group(1) or "").strip() in _PALACE_NAMES):
        problems.append("palace-label")
    if sum(1 for name in _PALACE_NAMES if name in norm) >= 2:
        problems.append("palace-inventory")
    if _TECHNICAL_STATE.search(norm):
        problems.append("technical-state")
    problems.extend(markers(norm))
    if is_technical_list(norm):
        problems.append("technical-list")
    return list(dict.fromkeys(problems))


def is_noi_gon_ready(text: str) -> bool:
    """May this approved one-liner be shown as a Nói gọn bullet? §11's screen."""
    return not noi_gon_problems(text)


def is_reader_ready(text: str) -> bool:
    """May this approved half-line stand as a level-2 bullet (Mặt thuận / Điểm cần lưu ý)?

    Looser than :func:`is_noi_gon_ready` — a level-2 bullet is allowed to be a palace-scoped
    statement, which a takeaway is not. What it may not be is **an instruction to go and read the
    chart**: a rule whose risk half is *"Cần đọc kỹ cung xung chiếu và sao mượn thì mới thấy rõ nội
    dung"* is telling the reader how to do astrology, which §2 puts at level 3 by default.
    """
    norm = _normalise(text)
    if not norm:
        return False
    if _TECHNICAL_STATE.search(norm):
        return False
    return is_user_facing(norm)
