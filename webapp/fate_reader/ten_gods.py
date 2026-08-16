"""The canonical thập thần (Ten Gods) ruleset — the only place a thập thần label may come from.

**Why this module exists.** A thập thần is a deterministic relation between the nhật can (day
master) and one other thiên can. It is a lookup, not a judgement: given ``(Ất, Kỷ)`` there is exactly
one answer, and it must be the same answer whether that Kỷ turns up in a natal pillar, in a tàng
can, in a Bát Tự đại vận, in a lưu niên, in a summary table or in a sentence of prose.

It was not. A shipped reading called Kỷ "Thiên Tài" on two pages and "Chính Tài" on two others, Tân
"Thất Sát" in one place and "Chính Quan" in another, and Mậu both ways — on one chart, with one day
master. That is not a difference of school. It is what happens when a fact is allowed to exist as
prose: the narrative layer re-derived the label from memory each time it needed one, and a model
asked to reason its way to a lookup will occasionally reason its way somewhere else.

So the fact is materialised here instead, and the architecture is the point:

    SOURCE → CANONICAL TABLE → VERSIONED RULESET → VALIDATION → LOCKED FACT → NARRATIVE

The narrative layer may **read, reference and explain** a locked fact. It may not **recalculate,
rename, override or infer an alternative** for one. Everything below serves that boundary.

**Four properties this module is built to have, each because losing it caused a real defect:**

1. **Materialised, not computed on demand.** :data:`CANONICAL` spells out all 100 combinations. A
   rule expressed only as code is a rule that has never been read; spelled out, all 100 cells are
   reviewable, diffable, and a wrong one shows up in a pull request rather than in a reading.

2. **Independently verified, then locked.** :func:`derive` re-derives every cell from first
   principles — ngũ hành sinh/khắc and same-or-opposite polarity — by a route that shares no data
   with the table. :func:`verify_table` compares the two, and it runs **at import**: a table that
   has been edited into disagreement with the rule it encodes cannot start. That is deliberate.
   Serving a confidently wrong thập thần is worse than not serving one, because nothing downstream
   can tell that it is wrong.

3. **Keyed on a language-independent id.** The primary key is ``INDIRECT_WEALTH``, never the string
   "Thiên Tài". A Vietnamese label is a *display* of the fact, so translating, re-spelling or
   re-toning it can never change what it means. :data:`LABELS` maps each id to vi/zh/en plus the
   group it belongs to.

4. **No fallback.** :func:`lookup` raises :class:`TenGodLookupError` for anything it does not know.
   There is deliberately no "unknown → ask the model" path and no default: a missing lookup must
   stop the Bát Tự section it belongs to, loudly, rather than quietly hand the question back to the
   layer this module exists to keep out of it.

**Exact label versus group.** ``Chính Tài`` and ``Thiên Tài`` are two different facts that share one
group, ``Tài``. Prose may say "thuộc nhóm Tài" — that is true and says less. It may not say "Chính
Tài" where the fact is "Thiên Tài", because that is a different fact wearing a true-sounding name.
:func:`fact` therefore returns the exact id *and* the group as separate fields, so a sentence can
use the softer one without the harder one being lost.

**Changing the table.** It is ``LOCKED``. A correction ships as a new version
(``BAZI_TEN_GODS_CANONICAL_v1.1``) with its own review, not as an edit to production data.
"""

from __future__ import annotations

#: The ruleset identity. Every label this module hands out belongs to this version.
RULESET_VERSION = "BAZI_TEN_GODS_CANONICAL_v1.0"

#: ``LOCKED`` means the table is frozen: a change ships as a new version, never as an edit here.
RULESET_STATUS = "LOCKED"

#: Where the rule comes from and how the table was checked, carried with the data rather than kept
#: in a commit message, so anything that renders the ruleset can show its provenance.
RULESET_SOURCE = {
    "rule": (
        "Thập thần = quan hệ ngũ hành giữa nhật can và thiên can mục tiêu, chia đôi theo âm dương: "
        "cùng cực là bên thiên/偏, khác cực là bên chính/正."
    ),
    "relations": (
        "đồng hành → Tỷ Kiên/Kiếp Tài; nhật can sinh → Thực Thần/Thương Quan; nhật can khắc → "
        "Thiên Tài/Chính Tài; bị khắc → Thất Sát/Chính Quan; được sinh → Thiên Ấn/Chính Ấn."
    ),
    "verification": (
        "Pass 1 bảng liệt kê đủ 100 tổ hợp; Pass 2 dựng lại toàn bộ bằng derive() từ sinh/khắc và "
        "âm dương, độc lập với bảng; Pass 3 đối chiếu nhãn với bộ nhãn Bát Tự đang dùng; Pass 4 "
        "khóa. verify_table() chạy ở import và trong check_fate_reader.py."
    ),
    "combinations": 100,
}

#: The ten canonical ids, in the order of the relation they name. Language-independent on purpose:
#: this — not a Vietnamese string — is what travels through the engine and into the prompt.
TEN_GOD_IDS = (
    "PEER", "ROB_WEALTH",                    # same element as the day master
    "EATING_GOD", "HURTING_OFFICER",         # what the day master generates
    "INDIRECT_WEALTH", "DIRECT_WEALTH",      # what the day master controls
    "SEVEN_KILLINGS", "DIRECT_OFFICER",      # what controls the day master
    "INDIRECT_RESOURCE", "DIRECT_RESOURCE",  # what generates the day master
)

#: The five groups. A group is a coarser true statement about an id, never a substitute for it.
TEN_GOD_GROUP_IDS = ("PEERS", "OUTPUT", "WEALTH", "OFFICER", "RESOURCE")

#: Display for each id, in every language the app renders, plus the group it belongs to. Adding a
#: language here cannot change a fact, which is the whole reason the key is an id.
LABELS: dict[str, dict[str, str]] = {
    "PEER": {
        "vi": "Tỷ Kiên", "zh": "比肩", "en": "Peer",
        "group": "PEERS", "groupVi": "Tỷ Kiếp",
    },
    "ROB_WEALTH": {
        "vi": "Kiếp Tài", "zh": "劫財", "en": "Rob Wealth",
        "group": "PEERS", "groupVi": "Tỷ Kiếp",
    },
    "EATING_GOD": {
        "vi": "Thực Thần", "zh": "食神", "en": "Eating God",
        "group": "OUTPUT", "groupVi": "Thực Thương",
    },
    "HURTING_OFFICER": {
        "vi": "Thương Quan", "zh": "傷官", "en": "Hurting Officer",
        "group": "OUTPUT", "groupVi": "Thực Thương",
    },
    "INDIRECT_WEALTH": {
        "vi": "Thiên Tài", "zh": "偏財", "en": "Indirect Wealth",
        "group": "WEALTH", "groupVi": "Tài",
    },
    "DIRECT_WEALTH": {
        "vi": "Chính Tài", "zh": "正財", "en": "Direct Wealth",
        "group": "WEALTH", "groupVi": "Tài",
    },
    "SEVEN_KILLINGS": {
        "vi": "Thất Sát", "zh": "七殺", "en": "Seven Killings",
        "group": "OFFICER", "groupVi": "Quan Sát",
    },
    "DIRECT_OFFICER": {
        "vi": "Chính Quan", "zh": "正官", "en": "Direct Officer",
        "group": "OFFICER", "groupVi": "Quan Sát",
    },
    "INDIRECT_RESOURCE": {
        "vi": "Thiên Ấn", "zh": "偏印", "en": "Indirect Resource",
        "group": "RESOURCE", "groupVi": "Ấn",
    },
    "DIRECT_RESOURCE": {
        "vi": "Chính Ấn", "zh": "正印", "en": "Direct Resource",
        "group": "RESOURCE", "groupVi": "Ấn",
    },
}

#: The ten thiên can, in order. Index parity is the polarity: even is dương, odd is âm.
STEMS = (
    "Giáp", "Ất", "Bính", "Đinh", "Mậu", "Kỷ", "Canh", "Tân", "Nhâm", "Quý",
)

#: Each stem's element, by the same index.
STEM_ELEMENT = (
    "Mộc", "Mộc", "Hỏa", "Hỏa", "Thổ", "Thổ", "Kim", "Kim", "Thủy", "Thủy",
)

#: Sinh (generating) and khắc (controlling) cycles. Used only by :func:`derive` — the independent
#: route — so the table below is never checked against something derived from itself.
_SINH = {"Mộc": "Hỏa", "Hỏa": "Thổ", "Thổ": "Kim", "Kim": "Thủy", "Thủy": "Mộc"}
_KHAC = {"Mộc": "Thổ", "Thổ": "Thủy", "Thủy": "Hỏa", "Hỏa": "Kim", "Kim": "Mộc"}


class TenGodLookupError(LookupError):
    """A thập thần was asked for and could not be answered from the canonical table.

    Raised rather than defaulted. Whatever asked must stop: there is no safe substitute for a fact
    the reader will be given as certain.
    """


#: **The canonical table.** ``CANONICAL[nhật can][can mục tiêu] -> ten god id``. All 100
#: combinations, written out. Do not edit: :func:`verify_table` checks every cell at import, and the
#: ruleset is ``LOCKED`` — a correction is a new version.
CANONICAL: dict[str, dict[str, str]] = {
    "Giáp": {
        "Giáp": "PEER",
        "Ất": "ROB_WEALTH",
        "Bính": "EATING_GOD",
        "Đinh": "HURTING_OFFICER",
        "Mậu": "INDIRECT_WEALTH",
        "Kỷ": "DIRECT_WEALTH",
        "Canh": "SEVEN_KILLINGS",
        "Tân": "DIRECT_OFFICER",
        "Nhâm": "INDIRECT_RESOURCE",
        "Quý": "DIRECT_RESOURCE",
    },
    "Ất": {
        "Giáp": "ROB_WEALTH",
        "Ất": "PEER",
        "Bính": "HURTING_OFFICER",
        "Đinh": "EATING_GOD",
        "Mậu": "DIRECT_WEALTH",
        "Kỷ": "INDIRECT_WEALTH",
        "Canh": "DIRECT_OFFICER",
        "Tân": "SEVEN_KILLINGS",
        "Nhâm": "DIRECT_RESOURCE",
        "Quý": "INDIRECT_RESOURCE",
    },
    "Bính": {
        "Giáp": "INDIRECT_RESOURCE",
        "Ất": "DIRECT_RESOURCE",
        "Bính": "PEER",
        "Đinh": "ROB_WEALTH",
        "Mậu": "EATING_GOD",
        "Kỷ": "HURTING_OFFICER",
        "Canh": "INDIRECT_WEALTH",
        "Tân": "DIRECT_WEALTH",
        "Nhâm": "SEVEN_KILLINGS",
        "Quý": "DIRECT_OFFICER",
    },
    "Đinh": {
        "Giáp": "DIRECT_RESOURCE",
        "Ất": "INDIRECT_RESOURCE",
        "Bính": "ROB_WEALTH",
        "Đinh": "PEER",
        "Mậu": "HURTING_OFFICER",
        "Kỷ": "EATING_GOD",
        "Canh": "DIRECT_WEALTH",
        "Tân": "INDIRECT_WEALTH",
        "Nhâm": "DIRECT_OFFICER",
        "Quý": "SEVEN_KILLINGS",
    },
    "Mậu": {
        "Giáp": "SEVEN_KILLINGS",
        "Ất": "DIRECT_OFFICER",
        "Bính": "INDIRECT_RESOURCE",
        "Đinh": "DIRECT_RESOURCE",
        "Mậu": "PEER",
        "Kỷ": "ROB_WEALTH",
        "Canh": "EATING_GOD",
        "Tân": "HURTING_OFFICER",
        "Nhâm": "INDIRECT_WEALTH",
        "Quý": "DIRECT_WEALTH",
    },
    "Kỷ": {
        "Giáp": "DIRECT_OFFICER",
        "Ất": "SEVEN_KILLINGS",
        "Bính": "DIRECT_RESOURCE",
        "Đinh": "INDIRECT_RESOURCE",
        "Mậu": "ROB_WEALTH",
        "Kỷ": "PEER",
        "Canh": "HURTING_OFFICER",
        "Tân": "EATING_GOD",
        "Nhâm": "DIRECT_WEALTH",
        "Quý": "INDIRECT_WEALTH",
    },
    "Canh": {
        "Giáp": "INDIRECT_WEALTH",
        "Ất": "DIRECT_WEALTH",
        "Bính": "SEVEN_KILLINGS",
        "Đinh": "DIRECT_OFFICER",
        "Mậu": "INDIRECT_RESOURCE",
        "Kỷ": "DIRECT_RESOURCE",
        "Canh": "PEER",
        "Tân": "ROB_WEALTH",
        "Nhâm": "EATING_GOD",
        "Quý": "HURTING_OFFICER",
    },
    "Tân": {
        "Giáp": "DIRECT_WEALTH",
        "Ất": "INDIRECT_WEALTH",
        "Bính": "DIRECT_OFFICER",
        "Đinh": "SEVEN_KILLINGS",
        "Mậu": "DIRECT_RESOURCE",
        "Kỷ": "INDIRECT_RESOURCE",
        "Canh": "ROB_WEALTH",
        "Tân": "PEER",
        "Nhâm": "HURTING_OFFICER",
        "Quý": "EATING_GOD",
    },
    "Nhâm": {
        "Giáp": "EATING_GOD",
        "Ất": "HURTING_OFFICER",
        "Bính": "INDIRECT_WEALTH",
        "Đinh": "DIRECT_WEALTH",
        "Mậu": "SEVEN_KILLINGS",
        "Kỷ": "DIRECT_OFFICER",
        "Canh": "INDIRECT_RESOURCE",
        "Tân": "DIRECT_RESOURCE",
        "Nhâm": "PEER",
        "Quý": "ROB_WEALTH",
    },
    "Quý": {
        "Giáp": "HURTING_OFFICER",
        "Ất": "EATING_GOD",
        "Bính": "DIRECT_WEALTH",
        "Đinh": "INDIRECT_WEALTH",
        "Mậu": "DIRECT_OFFICER",
        "Kỷ": "SEVEN_KILLINGS",
        "Canh": "DIRECT_RESOURCE",
        "Tân": "INDIRECT_RESOURCE",
        "Nhâm": "ROB_WEALTH",
        "Quý": "PEER",
    },
}


def _index(stem: str | int, what: str) -> int:
    """The index of a stem, by name or number. Raises rather than guessing."""
    if isinstance(stem, int):
        if 0 <= stem < 10:
            return stem
        raise TenGodLookupError(f"TEN_GOD_LOOKUP_ERROR: {what} index out of range: {stem!r}")
    try:
        return STEMS.index(str(stem))
    except ValueError:
        raise TenGodLookupError(f"TEN_GOD_LOOKUP_ERROR: unknown {what}: {stem!r}") from None


def derive(day_can: str | int, target_can: str | int) -> str:
    """Re-derive one cell from the rule itself, touching :data:`CANONICAL` not at all.

    This is the independent verification route, kept in the module it verifies so it cannot drift
    away from it. It is *not* the read path — production reads the table, so that what ships is what
    was reviewed.
    """
    day, target = _index(day_can, "day master"), _index(target_can, "target stem")
    day_element, target_element = STEM_ELEMENT[day], STEM_ELEMENT[target]
    same_polarity = (day % 2) == (target % 2)
    if target_element == day_element:
        return "PEER" if same_polarity else "ROB_WEALTH"
    if _SINH[day_element] == target_element:
        return "EATING_GOD" if same_polarity else "HURTING_OFFICER"
    if _KHAC[day_element] == target_element:
        return "INDIRECT_WEALTH" if same_polarity else "DIRECT_WEALTH"
    if _KHAC[target_element] == day_element:
        return "SEVEN_KILLINGS" if same_polarity else "DIRECT_OFFICER"
    return "INDIRECT_RESOURCE" if same_polarity else "DIRECT_RESOURCE"


def lookup(day_can: str | int, target_can: str | int) -> str:
    """The canonical ten god id for ``target_can`` seen from ``day_can``.

    Reads the locked table. No fallback, no default, no "ask the model": an unknown stem raises
    :class:`TenGodLookupError` and the caller must stop.
    """
    day, target = _index(day_can, "day master"), _index(target_can, "target stem")
    try:
        return CANONICAL[STEMS[day]][STEMS[target]]
    except KeyError:  # pragma: no cover — verify_table() makes this unreachable
        raise TenGodLookupError(
            f"TEN_GOD_LOOKUP_ERROR: no canonical entry for ({STEMS[day]}, {STEMS[target]}) "
            f"in {RULESET_VERSION}"
        ) from None


def label(ten_god_id: str, lang: str = "vi") -> str:
    """The display name of an id. Display only — never a key, never compared against."""
    entry = LABELS.get(ten_god_id)
    if not entry:
        raise TenGodLookupError(f"TEN_GOD_LOOKUP_ERROR: unknown ten god id: {ten_god_id!r}")
    return entry.get(lang) or entry["vi"]


def fact(day_can: str | int, target_can: str | int) -> dict:
    """The whole locked fact about one stem, as the narrative layer must receive it.

    Exact id and group travel as separate fields on purpose: prose may soften "Thiên Tài" to "nhóm
    Tài", but it may never spend the group's licence on a different exact label.
    """
    day, target = _index(day_can, "day master"), _index(target_can, "target stem")
    ten_god_id = lookup(day, target)
    display = LABELS[ten_god_id]
    return {
        "stem": STEMS[target],
        "element": STEM_ELEMENT[target],
        "yinYang": "DUONG" if target % 2 == 0 else "AM",
        "dayMaster": STEMS[day],
        "tenGodId": ten_god_id,
        "tenGodVi": display["vi"],
        "tenGodGroup": display["group"],
        "tenGodGroupVi": display["groupVi"],
        "ruleset": RULESET_VERSION,
    }


def table_for(day_can: str | int) -> dict[str, dict]:
    """All ten stems as seen from one day master — the renderable, injectable table."""
    day = _index(day_can, "day master")
    out: dict[str, dict] = {}
    for stem in STEMS:
        ten_god_id = lookup(day, stem)
        display = LABELS[ten_god_id]
        out[stem] = {
            "id": ten_god_id,
            "label": display["vi"],
            "group": display["groupVi"],
            "groupId": display["group"],
        }
    return out


def verify_table() -> list[str]:
    """Check the locked table against the rule, and against itself. Returns a list of problems.

    Four things are checked, because four different ways of being wrong have to be excluded:
    every combination present exactly once, every value a known id, every id's display complete,
    and every cell equal to what :func:`derive` computes independently.
    """
    problems: list[str] = []
    if len(CANONICAL) != 10:
        problems.append(f"expected 10 day masters, found {len(CANONICAL)}")
    for stem in STEMS:
        if stem not in CANONICAL:
            problems.append(f"missing day master: {stem}")
    for day_can, row in CANONICAL.items():
        if day_can not in STEMS:
            problems.append(f"unknown day master in table: {day_can!r}")
            continue
        if len(row) != 10:
            problems.append(f"{day_can}: expected 10 targets, found {len(row)}")
        for target in STEMS:
            if target not in row:
                problems.append(f"{day_can}: missing target {target}")
                continue
            got = row[target]
            if got not in LABELS:
                problems.append(f"{day_can}/{target}: unknown id {got!r}")
                continue
            expected = derive(day_can, target)
            if got != expected:
                problems.append(f"{day_can}/{target}: table says {got}, rule says {expected}")
    for ten_god_id in TEN_GOD_IDS:
        entry = LABELS.get(ten_god_id)
        if not entry:
            problems.append(f"no display for id {ten_god_id}")
            continue
        for field in ("vi", "zh", "en", "group", "groupVi"):
            if not entry.get(field):
                problems.append(f"{ten_god_id}: missing display field {field}")
        if entry.get("group") not in TEN_GOD_GROUP_IDS:
            problems.append(f"{ten_god_id}: unknown group {entry.get('group')!r}")
    return problems


# The table is verified at import, not in a test that someone can forget to run. A table edited into
# disagreement with the rule it encodes must not start: every consumer of this module presents its
# answer to the reader as certain, so there is no degraded mode worth having here.
_PROBLEMS = verify_table()
if _PROBLEMS:  # pragma: no cover — only reachable if the locked table is edited
    raise TenGodLookupError(
        f"TEN_GOD_LOOKUP_ERROR: {RULESET_VERSION} failed verification: " + "; ".join(_PROBLEMS)
    )
del _PROBLEMS
