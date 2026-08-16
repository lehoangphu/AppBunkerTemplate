"""The render layer — a document AST, and the structural faults a reading may not ship with.

**Why this module exists.** A reviewer reading a shipped profile found blocks that assert something
without ever having said the thing they assert it *from*. Not a matter of taste, and not a school
disagreement — four concrete shapes, all of them checkable::

    page 4 opens          "cả bốn chỉ ảnh hưởng gián tiếp…"      the sentence defining "cả bốn" is gone
    Bạn bè                "Trục giao tiếp: • nhưng Huynh Đệ gốc…"  a contrast with nothing to contrast
    Gia đình              "Tứ hóa:" → "chưa có quy tắc tổng hợp…"  a heading whose subject never arrives
    Con cái               "Thế chiếu: → <kết luận>"                a conclusion whose premise is missing

The reviewer was also right about the fix: **this is render validation, not prompt engineering.**
Asking the model to "write better" cannot catch it, because in three of those four cases the model
*did* write the premise and the pipeline removed it afterwards —

* :func:`synthesis.strip_violations` drops a rejected sentence, and the sentence after it opened with
  "nhưng";
* :func:`synthesis.strip_internal_ids` removes an aside that held nothing but an internal id, and the
  clause it was in went with it;
* a repair narrowed a line until only the no-rule disclaimer was left under its heading.

Every one of those is a *later* pass eating a premise, which is exactly the class of defect a prompt
cannot reach and a structural check catches every time.

**The rules, as filed.** The report specified them almost as pseudocode, and they are implemented as
written::

    section.premises.length == 0 && section.conclusions.length > 0     => BUILD_FAIL
    sentence startsWith("nhưng" | "đồng thời" | "tuy vậy")
        && no previous clause in same block                            => BUILD_FAIL

plus the two shapes the report's own examples show but did not spell out: a label with no body at
all, and a back-reference ("cả bốn") whose antecedent is nowhere in the document.

**Two consumers, one parse, and deliberately different consequences.**

============  =======================================================================================
`validate()`  the build gate. ``check_fate_reader.py`` runs it over engine-authored copy and over
              synthetic fixtures of all four shapes, and a violation fails the run. That is the
              BUILD_FAIL the report asked for, and it is where a *code* change that starts eating
              premises gets caught.
`repair()`    the runtime gate, on the last pass before prose reaches a person. A reader must not be
              shown a broken block, and must not be shown an error page either — so the fault is
              removed deterministically and logged. It **never invents a premise**: it deletes the
              unsupported claim, or drops a connective that has nothing to connect. A missing
              sentence is recoverable; an assertion with no grounds is what the reviewer objected to.
============  =======================================================================================

**What a block is.** The same unit the reader sees. The client promotes an inline ``Label:`` to its
own row (``splitBlock`` in ``fate_reader.js``), so a label starts a block and owns the prose until
the next label, bullet or blank line. A bullet is its own block, because on the page it is its own
line — which is precisely why "Trục giao tiếp: • nhưng Huynh Đệ gốc…" reads as broken: the bullet is
the whole visual unit and it opens on a contrast.

**Why the exemption list is short and named.** Two blocks in this app are conclusion-only *by
design*: ``Nói gọn`` and ``Nói bằng hình ảnh`` restate the section above them in plain words, and
their premises are the whole section, deliberately. They are engine-authored labels, so they are
exempted by name in :data:`CONCLUSION_ONLY_LABELS` rather than by a heuristic that would quietly
excuse the real defect too.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

# --- Violation codes ------------------------------------------------------------------------------

#: A block concludes without ever stating a premise — the report's first rule.
VIOLATION_CONCLUSION_WITHOUT_PREMISE = "RENDER_CONCLUSION_WITHOUT_PREMISE"

#: A clause opens on "nhưng" / "đồng thời" / "tuy vậy" with nothing before it — the second rule.
VIOLATION_DANGLING_CONNECTIVE = "RENDER_DANGLING_CONNECTIVE"

#: A ``Label:`` that promises a subject and delivers no clause that states one.
VIOLATION_LABEL_WITHOUT_BODY = "RENDER_LABEL_WITHOUT_BODY"

#: A back-reference ("cả bốn") whose antecedent is not in the document.
VIOLATION_DANGLING_ANAPHOR = "RENDER_DANGLING_ANAPHOR"

#: Every code this module can emit. All of them fail the build.
BUILD_FAIL_CODES = (
    VIOLATION_CONCLUSION_WITHOUT_PREMISE,
    VIOLATION_DANGLING_CONNECTIVE,
    VIOLATION_LABEL_WITHOUT_BODY,
    VIOLATION_DANGLING_ANAPHOR,
)

# --- Clause roles ---------------------------------------------------------------------------------

ROLE_PREMISE = "PREMISE"
ROLE_CONCLUSION = "CONCLUSION"

#: A clause that is neither — a disclaimer, a heading fragment, a bare connective. It supports
#: nothing, so it can never satisfy the premise requirement, which is the whole point of having a
#: third role rather than defaulting everything to premise.
ROLE_NEITHER = "NEITHER"

# --- Vocabulary -----------------------------------------------------------------------------------
#
# Matched tone-insensitively on a normalised copy so a missing diacritic cannot walk a defect past
# the check, and anchored to the start of the clause: "nhưng" mid-sentence is ordinary Vietnamese and
# is not this defect. The lists are deliberately literal — the report named three connectives and the
# rest are their immediate synonyms, all of which have the same property: they are *two-part* words
# that are ungrammatical without a first part.

#: Connectives that require something before them, in the same block.
#:
#: **"song" is deliberately absent, and it is the instructive omission.** As a conjunction it means
#: *but*, but in this app's vocabulary "song" is overwhelmingly the numeral prefix of a Tử Vi term —
#: song Lộc, song Quyền, song Hỷ — and the chart brief is full of lines that open on exactly that.
#: A connective list assembled from a grammar book rather than from this corpus flagged two lines of
#: the engine's own brief on the first run. Any opener added here must be checked the same way.
CONTRAST_OPENERS = (
    "nhưng", "nhưng mà", "thế nhưng", "tuy vậy", "tuy nhiên", "tuy thế", "dù vậy", "dẫu vậy",
    "đồng thời", "mặt khác", "ngược lại", "trái lại", "trong khi đó", "bù lại",
    "however", "but", "yet", "meanwhile", "on the other hand", "at the same time", "conversely",
)

#: Openers that mark the clause as a conclusion drawn from something already said.
#:
#: **Bare "nên" is deliberately absent.** In Vietnamese it is ambiguous — "cho nên" is *therefore*,
#: but a clause opening on a bare "nên" is nearly always the modal *should* ("Lời khuyên: nên giữ
#: nhịp đều"). Counting it as a conclusion would make every advice block premise-less, and the
#: runtime repair would then delete perfectly good advice. Only the unambiguous forms are listed:
#: each of them is a two-part construction that is ungrammatical without something before it, which
#: is exactly the property this check relies on.
CONCLUSION_OPENERS = (
    "cho nên", "vì vậy", "vì thế", "do đó", "do vậy", "bởi vậy", "vậy nên", "kết luận",
    "tóm lại", "nói gọn lại", "nghĩa là", "tức là", "suy ra", "kéo theo", "hệ quả", "vì lẽ đó",
    "therefore", "hence", "thus", "in short", "which means", "as a result", "consequently",
)

#: An arrow the model uses to mean "and therefore". A clause that opens on one is a conclusion, and
#: it is the exact shape the report quoted for Con cái ("Thế chiếu: → kết luận").
_ARROW_OPENER = re.compile(r"^\s*(?:→|=>|➔|⇒|->)\s*")

#: Back-references that name a set the reader must already have been given.
ANAPHOR_OPENERS = {
    "cả hai": 2, "cả ba": 3, "cả bốn": 4, "cả năm": 5, "cả sáu": 6,
    "hai điều đó": 2, "ba điều đó": 3, "bốn điều đó": 4,
    "all four": 4, "all three": 3, "both of them": 2,
}

#: The cardinal each anaphor demands, spelled the ways a document might have spelled it.
_CARDINAL_FORMS = {
    2: ("hai", "2", "two"),
    3: ("ba", "3", "three"),
    4: ("bốn", "4", "four"),
    5: ("năm", "5", "five"),
    6: ("sáu", "6", "six"),
}

#: Labels whose block is conclusion-only **by design** — their premises are the section above them.
#: Engine-authored, so they are named rather than guessed at.
CONCLUSION_ONLY_LABELS = (
    "nói gọn", "nói bằng hình ảnh", "in plain words", "in plain images",
)

#: The no-rule disclaimer. It is correct and required output, and it is *not* a premise: it says the
#: ruleset has nothing to offer, which supports no conclusion at all. Treating it as a premise is how
#: the "Tứ hóa:" block passed for a block with content.
_DISCLAIMER_MARKERS = (
    "chưa có quy tắc tổng hợp",
    "chưa có quy tắc có tên",
    "không có quy tắc tổng hợp",
    "no synthesis rule",
)

#: Bullet and panel markers that open their own visual row.
_BULLET_RE = re.compile(r"^\s*(?:[•▪◦‣\-–—*]|[▸▹]|\d+[.)])\s+")

#: An inline ``Label:`` — a short Title-case-ish phrase ending in a colon. Kept tight (at most five
#: words, no sentence punctuation inside) for the same reason the client's version is: an ordinary
#: mid-sentence colon must not be mistaken for a heading.
_LABEL_RE = re.compile(
    r"^\s*([^\s:.!?][^:.!?\n]{0,60}?)\s*:\s*(?=\S|$)"
)

#: Sentence boundary. The same shape ``synthesis`` uses, minus the newline split, because this module
#: does its own line handling.
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?;])\s+")

#: How many times :func:`repair` may run over its own output. Removing a block can expose the next
#: fault, but the document shrinks every pass, so this is a guard against a pathological input rather
#: than a real limit — three passes is far more than any observed reading needs.
_MAX_REPAIR_PASSES = 3


def _flat(text: str) -> str:
    """Lower-case and tone-stripped, so a missing diacritic cannot smuggle a defect past the check."""
    decomposed = unicodedata.normalize("NFD", str(text or ""))
    stripped = "".join(c for c in decomposed if unicodedata.category(c) != "Mn")
    return unicodedata.normalize("NFC", stripped).replace("đ", "d").replace("Đ", "D").lower()


def _has_content(text: str) -> bool:
    return any(c.isalnum() for c in str(text or ""))


def _opens_with(flat_text: str, openers) -> str:
    """The longest opener ``flat_text`` starts with, as a whole word, or ``""``."""
    best = ""
    for opener in openers:
        flat_opener = _flat(opener)
        if not flat_text.startswith(flat_opener):
            continue
        tail = flat_text[len(flat_opener):]
        if tail and (tail[0].isalnum() or tail[0] in "_"):
            continue  # "songs" is not "song"
        if len(flat_opener) > len(best):
            best = flat_opener
    return best


# --- The AST --------------------------------------------------------------------------------------


@dataclass
class Clause:
    """One sentence of a block, with the role it plays in that block's argument."""

    text: str
    role: str
    index: int
    line: int
    #: The contrast opener this clause begins with, if any — what makes it need an antecedent.
    contrast: str = ""
    #: The anaphor this clause opens on, if any, and how many items it demands.
    anaphor: str = ""
    anaphor_count: int = 0

    @property
    def is_premise(self) -> bool:
        return self.role == ROLE_PREMISE

    @property
    def is_conclusion(self) -> bool:
        return self.role == ROLE_CONCLUSION


@dataclass
class Block:
    """One visual unit of the reading: a labelled run, a bullet, or a paragraph."""

    label: str
    clauses: list[Clause] = field(default_factory=list)
    line: int = 0
    bullet: bool = False

    @property
    def premises(self) -> list[Clause]:
        return [c for c in self.clauses if c.is_premise]

    @property
    def conclusions(self) -> list[Clause]:
        return [c for c in self.clauses if c.is_conclusion]

    @property
    def conclusion_only_by_design(self) -> bool:
        flat = _flat(self.label).strip(" :")
        return any(flat.startswith(_flat(name)) for name in CONCLUSION_ONLY_LABELS)


@dataclass
class Document:
    """A parsed reading. ``blocks`` are in reading order; ``text`` is what was parsed."""

    text: str
    blocks: list[Block] = field(default_factory=list)

    @property
    def clauses(self) -> list[Clause]:
        return [clause for block in self.blocks for clause in block.clauses]


def _classify(sentence: str) -> Clause:
    """One sentence's role and openers. Order matters: a contrast opener is checked first, because
    "nhưng do đó…" is a dangling contrast before it is anything else."""
    flat = _flat(sentence).lstrip()
    arrow = bool(_ARROW_OPENER.match(sentence))
    if arrow:
        flat = _flat(_ARROW_OPENER.sub("", sentence)).lstrip()

    contrast = _opens_with(flat, CONTRAST_OPENERS)
    anaphor = ""
    anaphor_count = 0
    probe = flat[len(contrast):].lstrip() if contrast else flat
    for phrase, count in ANAPHOR_OPENERS.items():
        flat_phrase = _flat(phrase)
        if probe.startswith(flat_phrase):
            anaphor, anaphor_count = phrase, count
            break

    if any(marker in flat for marker in (_flat(m) for m in _DISCLAIMER_MARKERS)):
        role = ROLE_NEITHER
    elif arrow or _opens_with(probe, CONCLUSION_OPENERS):
        role = ROLE_CONCLUSION
    elif not _has_content(sentence):
        role = ROLE_NEITHER
    else:
        role = ROLE_PREMISE

    return Clause(
        text=sentence.strip(),
        role=role,
        index=0,
        line=0,
        contrast=contrast,
        anaphor=anaphor,
        anaphor_count=anaphor_count,
    )


def _split_sentences(text: str) -> list[str]:
    return [s.strip() for s in _SENTENCE_SPLIT.split(str(text or "")) if s.strip()]


def parse(text: str) -> Document:
    """Parse a reading into blocks and clauses — the AST both gates read.

    A line starting with a bullet is its own block. A line starting with a ``Label:`` opens a
    labelled block, and any plain lines that follow belong to it until the next label, bullet or
    blank line. Everything else is a paragraph block. That is the unit the reader sees, which is the
    only unit a structural claim about "this block concludes without a premise" can honestly be made
    about.
    """
    document = Document(text=str(text or ""))
    current: Block | None = None
    clause_index = 0

    for line_no, raw in enumerate(document.text.split("\n")):
        line = raw.rstrip()
        if not line.strip():
            current = None
            continue

        bullet_match = _BULLET_RE.match(line)
        body = line[bullet_match.end():] if bullet_match else line.strip()

        label = ""
        label_match = _LABEL_RE.match(body)
        if label_match and not _flat(label_match.group(1)).strip().endswith((".", "!", "?")):
            candidate = label_match.group(1).strip()
            # At most five words, and no sentence-ending punctuation inside — the same tightness the
            # client's INLINE_HEADING uses, so a mid-sentence colon is never read as a heading.
            if 0 < len(candidate.split()) <= 5:
                label = candidate
                body = body[label_match.end():].strip()

        if bullet_match or label or current is None:
            current = Block(label=label, line=line_no, bullet=bool(bullet_match))
            document.blocks.append(current)

        for sentence in _split_sentences(body):
            clause = _classify(sentence)
            clause.index = clause_index
            clause.line = line_no
            clause_index += 1
            current.clauses.append(clause)

    return document


# --- The gate -------------------------------------------------------------------------------------


def _antecedent_for(document: Document, clause: Clause) -> bool:
    """Whether the document, before ``clause``, ever named the set an anaphor refers back to.

    Deliberately generous: any earlier clause carrying the cardinal in any of its spellings counts.
    The defect being caught is the *total* disappearance of the defining sentence — which is what
    happened when "bốn hóa …" was removed and "cả bốn chỉ ảnh hưởng gián tiếp" was left to open a
    page — not a subtle disagreement about what the four things were.
    """
    forms = tuple(_flat(f) for f in _CARDINAL_FORMS.get(clause.anaphor_count, ()))
    if not forms:
        return True
    for other in document.clauses:
        if other.index >= clause.index:
            break
        flat = _flat(other.text)
        if any(re.search(rf"(?<![0-9a-z]){re.escape(f)}(?![0-9a-z])", flat) for f in forms):
            return True
    return False


def validate(text: str) -> list[dict]:
    """Every structural fault in a rendered reading. A non-empty result is a **BUILD_FAIL**.

    The four rules, in the order the report gave them plus the two its examples imply. Each violation
    carries the block, the clause and a message naming what is missing, so a failure says which
    paragraph to look at rather than "the document is malformed".
    """
    document = parse(text)
    violations: list[dict] = []

    for block in document.blocks:
        where = block.label or (block.clauses[0].text[:40] if block.clauses else "")

        # Rule 2 — a contrast with nothing before it *in the same block*.
        for position, clause in enumerate(block.clauses):
            if clause.contrast and position == 0:
                violations.append(
                    {
                        "code": VIOLATION_DANGLING_CONNECTIVE,
                        "block": where,
                        "line": clause.line,
                        "sentence": clause.text,
                        "connective": clause.contrast,
                        "message": (
                            f"Khối “{where}” mở đầu bằng liên từ đối lập “{clause.contrast}” nhưng "
                            "không có mệnh đề nào trước nó trong cùng khối — vế thứ nhất đã mất."
                        ),
                    }
                )

        # The anaphor rule — a back-reference whose antecedent is nowhere in the document.
        for clause in block.clauses:
            if clause.anaphor and not _antecedent_for(document, clause):
                violations.append(
                    {
                        "code": VIOLATION_DANGLING_ANAPHOR,
                        "block": where,
                        "line": clause.line,
                        "sentence": clause.text,
                        "anaphor": clause.anaphor,
                        "message": (
                            f"“{clause.anaphor}” quy chiếu về một tập hợp mà bản đọc chưa bao giờ "
                            f"nêu ({clause.anaphor_count} mục) — câu định nghĩa đã biến mất."
                        ),
                    }
                )

        if block.conclusion_only_by_design:
            continue

        # Every line the block occupies, so a repair drops the whole unit rather than the line the
        # fault happened to be reported on. "Thế chiếu:" and its "→ kết luận" are two lines of one
        # block, and dropping only the first leaves exactly the orphan conclusion being complained
        # about.
        block_lines = sorted({block.line} | {clause.line for clause in block.clauses})

        # Rule 1 — as filed: conclusions with no premise.
        if block.conclusions and not block.premises:
            violations.append(
                {
                    "code": VIOLATION_CONCLUSION_WITHOUT_PREMISE,
                    "block": where,
                    "line": block.line,
                    "lines": block_lines,
                    "sentence": block.conclusions[0].text,
                    "message": (
                        f"Khối “{where}” có {len(block.conclusions)} kết luận nhưng 0 tiền đề — "
                        "kết luận không có căn cứ nào trong chính khối."
                    ),
                }
            )

        # A label that promises a subject and never states one. The Gia đình case: the heading said
        # "Tứ hóa:" and the body only reported that the ruleset has no rule, then moved on.
        #
        # A label with **no clauses at all** in a document that is nothing else is not this defect —
        # it is a UI label whose body is supplied at render time ("Đã nghe:", "So với:", "Heard:").
        # Six of those shipped strings failed the first version of this rule, which is exactly what
        # validating the gate against the app's own copy is for.
        if block.label and block.clauses and not block.premises:
            violations.append(
                {
                    "code": VIOLATION_LABEL_WITHOUT_BODY,
                    "block": where,
                    "line": block.line,
                    "lines": block_lines,
                    "sentence": block.clauses[0].text,
                    "message": (
                        f"Tiêu đề “{block.label}:” không có mệnh đề nào nói về chính chủ đề đó — "
                        "chỉ còn câu 'chưa có quy tắc', hoặc chỉ còn một vế treo."
                    ),
                }
            )
        elif block.label and not block.clauses and len(document.blocks) > 1:
            violations.append(
                {
                    "code": VIOLATION_LABEL_WITHOUT_BODY,
                    "block": where,
                    "line": block.line,
                    "lines": block_lines,
                    "sentence": "",
                    "message": (
                        f"Tiêu đề “{block.label}:” không có nội dung nào theo sau trong bản đọc."
                    ),
                }
            )

    return violations


# --- The runtime repair ---------------------------------------------------------------------------
#
# A reader must not be shown a broken block, and must not be shown an error page either. So the
# runtime removes the fault instead of failing, deterministically, and never by writing a premise it
# does not have: an invented premise is a fabricated fact, which is worse than the shortened section
# it would be papering over. What it may do is delete an assertion nothing supports, and drop a
# connective that has nothing to connect — both of which leave the reader with less text and nothing
# false.


def _strip_connective(sentence: str, connective: str) -> str:
    """Remove a leading connective and tidy what it leaves. Returns "" if nothing survives."""
    pattern = re.compile(
        r"^\s*(?:→|=>|➔|⇒|->)?\s*" + r"\s+".join(re.escape(w) for w in connective.split()),
        re.I,
    )
    # The stored connective is tone-stripped, so match on the flattened copy and cut by length.
    flat = _flat(sentence)
    match = pattern.match(flat)
    if not match:
        return sentence
    rest = sentence[match.end():]
    rest = re.sub(r"^\s*[,;:–—-]\s*", "", rest).strip()
    if not _has_content(rest):
        return ""
    return rest[:1].upper() + rest[1:]


def repair(text: str, _depth: int = 0) -> tuple[str, list[dict]]:
    """Remove the structural faults deterministically. Returns ``(text, repairs)``.

    Line-based, so the reading keeps its shape — the client finds the closing panels by their label
    *at the start of a line*, and a repair that reflowed the document would cost a section its
    tinted box exactly as an earlier sentence-dropper did.

    It runs to a fixed point (bounded), because removing a block can expose the next one: dropping
    the premise-less block above a contrast leaves that contrast opening its own block, which is the
    same defect one paragraph later.
    """
    if not text or not str(text).strip():
        return text, []

    violations = validate(text)
    if not violations:
        return text, []

    lines = str(text).split("\n")
    repairs: list[dict] = []
    drop_lines: set[int] = set()

    for violation in violations:
        line_no = int(violation.get("line", -1))
        if line_no < 0 or line_no >= len(lines) or line_no in drop_lines:
            continue
        code = violation["code"]

        if code == VIOLATION_DANGLING_CONNECTIVE:
            original = lines[line_no]
            bullet = _BULLET_RE.match(original)
            prefix = original[: bullet.end()] if bullet else ""
            body = original[len(prefix):]
            label_match = _LABEL_RE.match(body)
            head = ""
            if label_match and 0 < len(label_match.group(1).split()) <= 5:
                head = body[: label_match.end()]
                body = body[label_match.end():]
            fixed = _strip_connective(body.strip(), violation.get("connective", ""))
            if fixed:
                lines[line_no] = (prefix + head + fixed).rstrip()
                repairs.append({**violation, "action": "dropped-connective"})
            else:
                drop_lines.add(line_no)
                repairs.append({**violation, "action": "dropped-line"})
            continue

        if code == VIOLATION_DANGLING_ANAPHOR:
            drop_lines.add(line_no)
            repairs.append({**violation, "action": "dropped-line"})
            continue

        if code in (VIOLATION_CONCLUSION_WITHOUT_PREMISE, VIOLATION_LABEL_WITHOUT_BODY):
            # The whole block goes, not the line the fault was reported on: a label and the
            # conclusion it introduces are two lines of one unit, and dropping half of it leaves
            # precisely the orphan the reviewer reported.
            for index in violation.get("lines") or [line_no]:
                if 0 <= int(index) < len(lines):
                    drop_lines.add(int(index))
            repairs.append({**violation, "action": "dropped-block"})

    kept = [line for index, line in enumerate(lines) if index not in drop_lines]
    out = re.sub(r"\n{3,}", "\n\n", "\n".join(kept)).strip()

    if _depth < _MAX_REPAIR_PASSES and out != str(text) and validate(out):
        out, more = repair(out, _depth + 1)
        repairs.extend(more)
    return out, repairs
