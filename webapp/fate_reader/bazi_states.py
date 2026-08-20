"""Bát Tự technical states — the deterministic layer between canonical facts and interpretation.

**Why this module exists.** The Bát Tự engine already computes a great deal correctly and none of it
reaches a normal reader. :mod:`fate_reader.ten_gods` locks all 100 thập thần cells,
:mod:`fate_reader.strength` locks the seasonal table and the three gates, and
``chart["elementBalance"]`` carries both, stamped with the ruleset that produced them. What was
missing is the step *after* the facts and *before* the prose:

    CANONICAL BAZI FACTS  →  **BAZI TECHNICAL STATES**  →  BAZI PRODUCT INTERPRETATION

A product rule may not fire on a raw fact. It fires on a **named state** — ``PROMINENT``,
``LEANING_STRONG``, ``ABSENT_OR_MINIMAL`` — and this module is the only place a state may be
derived. Everything here is a pure function of what the engine already published; nothing is
recomputed, nothing is weighted, and no number invented here is ever shown to a reader.

**Three rules this module is built to keep.**

1. **It never recalculates a locked fact.** The day master, its strength verdict, the ten god labels
   and the seasonal states are read from ``elementBalance`` exactly as the locked rulesets produced
   them. If a verdict is wrong, it is wrong in :mod:`fate_reader.strength` and is fixed there — see
   the task's standing instruction to stop and report rather than silently repair.

2. **A state is derivable or it does not exist.** :data:`PROMINENCE_IDS` exist because the gates
   already answer them; ``格局`` does not exist here, because the engine has no deterministic 格局
   and inventing one in an interpretation layer is exactly the substitution this app has been bitten
   by before. :func:`structure_state` reports *cấu trúc nổi bật* — prominent ten gods — and says in
   its own payload that it is **not** a classical 格局 determination.

3. **Dụng Thần is gated, not guessed.** :func:`dung_than_audit` inspects the engine and reports
   ``DUNG_THAN_NOT_READY``, with the evidence for that verdict. There is no code path anywhere that
   produces a Dụng/Hỷ/Kỵ conclusion, and the rest of the Bát Tự reading is deliberately independent
   of one so that the gate costs the reader nothing else.
"""

from __future__ import annotations

from . import strength as _strength
from . import ten_gods as _ten_gods

#: The identity of this state layer. A change to how a state is derived ships as a new version.
STATES_VERSION = "FR_BAZI_TECHNICAL_STATES_v1.0"

# --- Vocabulary ----------------------------------------------------------------------------------
#
# Ids, never Vietnamese strings, for the reason ten_gods.py keys on INDIRECT_WEALTH: a display name
# is a rendering of a state, so re-wording it must not be able to change what a rule matched on.

#: How strongly a thập thần group is expressed in this chart. §13 of the brief permits these four
#: **only if deterministically derivable**, so they are defined purely as a function of the locked
#: strength verdict and its gates — see :func:`_prominence_of`.
PROMINENCE_IDS = ("PROMINENT", "PRESENT", "WEAKLY_EXPRESSED", "ABSENT_OR_MINIMAL")

PROMINENCE_LABELS: dict[str, dict[str, str]] = {
    "PROMINENT": {"vi": "nổi rõ", "en": "prominent"},
    "PRESENT": {"vi": "có mặt", "en": "present"},
    "WEAKLY_EXPRESSED": {"vi": "mờ nhạt", "en": "weakly expressed"},
    "ABSENT_OR_MINIMAL": {"vi": "khuyết", "en": "absent or minimal"},
}

#: The five human dimensions the ten gods are grouped into (§12). These are the group ids
#: :mod:`fate_reader.ten_gods` already uses, so the grouping is not a second opinion about which god
#: belongs where — it is the locked one, given a reader-facing name.
GROUP_IDS = ("PEERS", "OUTPUT", "WEALTH", "OFFICER", "RESOURCE")

#: ``elementBalance["tenGods"]`` and ``["tenGodStrength"]`` are keyed by the Vietnamese group name,
#: so this is the bridge from that key to the language-independent id everything here matches on.
GROUP_ID_BY_VI = {
    "Tỷ Kiếp": "PEERS",
    "Thực Thương": "OUTPUT",
    "Tài": "WEALTH",
    "Quan Sát": "OFFICER",
    "Ấn": "RESOURCE",
}
GROUP_VI_BY_ID = {v: k for k, v in GROUP_ID_BY_VI.items()}

#: What each group *is*, in one reader-facing phrase. §12 asks for exactly this: the technical group
#: turned into something someone can recognise about themselves without learning the vocabulary.
GROUP_HUMAN_VI = {
    "PEERS": "bản thân, sự tự chủ, bạn đồng trang lứa và cạnh tranh",
    "OUTPUT": "cách thể hiện, tạo ra sản phẩm, sáng tạo và giao tiếp",
    "WEALTH": "nguồn lực, tiền bạc, khả năng triển khai và quản lý vật chất",
    "OFFICER": "trách nhiệm, kỷ luật, chuẩn mực, áp lực và quyền hạn",
    "RESOURCE": "học hỏi, tư duy, chỗ dựa, kiến thức và sự che chở",
}

#: The short label a card may use for a group.
GROUP_SHORT_VI = {
    "PEERS": "Tự chủ",
    "OUTPUT": "Thể hiện",
    "WEALTH": "Nguồn lực",
    "OFFICER": "Trách nhiệm",
    "RESOURCE": "Học hỏi",
}

#: How present an element is in the tứ trụ, as a *state* rather than as its count. The count is
#: evidence and stays evidence: it is carried alongside and is never the thing a rule matches on.
ELEMENT_PRESENCE_IDS = ("ABUNDANT", "SUPPORTED", "THIN", "ABSENT")

ELEMENT_PRESENCE_LABELS = {
    "ABUNDANT": {"vi": "dày"},
    "SUPPORTED": {"vi": "đủ dùng"},
    "THIN": {"vi": "mỏng"},
    "ABSENT": {"vi": "khuyết"},
}

#: The audit verdict for Dụng Thần. There is exactly one value this deployment can produce.
DUNG_THAN_NOT_READY = "DUNG_THAN_NOT_READY"
DUNG_THAN_READY = "DUNG_THAN_READY"

#: What a structure report is allowed to call itself. The engine has no 格局 determination, so a
#: prominence-based summary must say so in its own payload rather than borrow the authority of one.
STRUCTURE_NOT_CLASSICAL = "BAZI_STRUCTURE_NOT_CLASSICAL"


class BaziStateError(RuntimeError):
    """A Bát Tự state was asked for and the canonical facts to derive it were not present.

    Raised rather than defaulted, for the same reason :class:`ten_gods.TenGodLookupError` is: a
    state that quietly becomes a default is a rule firing on a chart it was never about.
    """


def _balance(chart: dict) -> dict:
    balance = (chart or {}).get("elementBalance") or {}
    if not balance.get("dayMasterStrength"):
        raise BaziStateError(
            "BAZI_STATE_ERROR: chart has no elementBalance.dayMasterStrength — the strength "
            "ruleset must run before any Bát Tự state can be derived"
        )
    return balance


# --- Day master ----------------------------------------------------------------------------------


def _gate_details(verdict: dict) -> tuple[dict, ...]:
    """The gates as Level 3 shows them: label, pass/fail and the sentence that proves it.

    Carried into the state payload rather than left in ``elementBalance`` because Level 3 is served
    from the states — and §8/§25 are explicit that đắc lệnh, đắc địa, đắc thế, thấu can and thông
    căn must remain available under *Xem cơ sở Bát Tự*. Hiding the machinery from the first card
    (§5) is not the same as deleting it.
    """
    out = []
    for gate in verdict.get("gates") or []:
        out.append({
            "id": gate.get("id", ""),
            "label": gate.get("label", ""),
            "passed": bool(gate.get("passed")),
            "evidence": gate.get("evidence", ""),
        })
    return tuple(out)


def day_master_state(chart: dict) -> dict:
    """The nhật chủ as a state: which stem, which element, its polarity and its strength verdict.

    The verdict is **read**, never recomputed. ``strengthVerdict`` is one of
    :data:`strength.STRENGTH_IDS` and arrives already stamped with the rule id that produced it, so
    a rule matching on it is matching on a locked fact rather than on this module's opinion.
    """
    balance = _balance(chart)
    day_master = balance.get("dayMaster") or {}
    verdict = balance.get("dayMasterStrength") or {}
    stem = day_master.get("can") or verdict.get("can") or ""
    if stem not in _ten_gods.STEMS:
        raise BaziStateError(f"BAZI_STATE_ERROR: unknown day master stem {stem!r}")
    index = _ten_gods.STEMS.index(stem)
    return {
        "statesVersion": STATES_VERSION,
        "stem": stem,
        "element": _ten_gods.STEM_ELEMENT[index],
        "polarity": "DUONG" if index % 2 == 0 else "AM",
        "polarityVi": "dương" if index % 2 == 0 else "âm",
        "strengthVerdict": verdict.get("verdict", ""),
        "strengthVerdictVi": verdict.get("verdictVi", ""),
        "seasonalState": verdict.get("seasonalState", ""),
        "seasonalStateVi": verdict.get("seasonalStateVi", ""),
        "gatesPassed": verdict.get("gatesPassed", 0),
        "gatesTotal": verdict.get("gatesTotal", 3),
        "gates": _gate_details(verdict),
        "rooted": bool(day_master.get("rooted")),
        "rootNote": day_master.get("rootNote", ""),
        "monthNote": day_master.get("monthNote", ""),
        "monthBranch": verdict.get("monthBranch", ""),
        "monthElement": verdict.get("monthElement", ""),
        "strengthRuleId": verdict.get("strengthRuleId", ""),
        "ruleset": verdict.get("ruleset", ""),
    }


# --- Ten god prominence --------------------------------------------------------------------------


def _gate_passed(verdict: dict, gate_id: str) -> bool:
    for gate in verdict.get("gates") or []:
        if gate.get("id") == gate_id:
            return bool(gate.get("passed"))
    return False


def _prominence_of(verdict: dict) -> str:
    """One of :data:`PROMINENCE_IDS`, from the locked verdict and its gates. Nothing else.

    §13 of the brief allows these states **only if deterministically derivable**, and forbids showing
    a raw score. So the derivation is stated in full here and uses no number that is not already a
    published gate result:

    * no occurrence at all → ``ABSENT_OR_MINIMAL``. The strength ruleset calls this ``ABSENT``
      (khuyết) and is emphatic that it is not a soft form of weak, so it keeps its own state.
    * ``STRONG`` (three gates), or ``LEANING_STRONG`` **that is also thấu can** → ``PROMINENT``.
      Thấu can is the difference between a force that is visible in the chart's stems and one that
      only exists inside the branches; a reading that leads on the second reads as an assertion the
      reader cannot see.
    * ``LEANING_STRONG`` without thấu can, or ``LEANING_WEAK`` **with** it → ``PRESENT``.
    * everything else → ``WEAKLY_EXPRESSED``.

    Note what is *not* here: the occurrence count. It never decides a state, exactly as
    ``strength.RULESET_SOURCE["notCounted"]`` requires — it travels beside the state as evidence.
    """
    grade = verdict.get("verdict", "")
    if grade == "ABSENT":
        return "ABSENT_OR_MINIMAL"
    visible = _gate_passed(verdict, "THAU_CAN")
    if grade == "STRONG" or (grade == "LEANING_STRONG" and visible):
        return "PROMINENT"
    if grade == "LEANING_STRONG" or (grade == "LEANING_WEAK" and visible):
        return "PRESENT"
    return "WEAKLY_EXPRESSED"


#: The order the five groups are always reported in. Fixed so two runs over one chart produce the
#: same reading — the same reason ``product_interpretation.evaluate`` sorts its firings.
GROUP_ORDER = ("PEERS", "OUTPUT", "WEALTH", "OFFICER", "RESOURCE")

#: Prominence, most expressed first, for ordering a reading rather than for scoring a chart.
PROMINENCE_RANK = {"PROMINENT": 3, "PRESENT": 2, "WEAKLY_EXPRESSED": 1, "ABSENT_OR_MINIMAL": 0}


def ten_god_group_states(chart: dict) -> dict[str, dict]:
    """Every thập thần group as a state, keyed by group id.

    Each entry carries the group's element **on this chart** — which is what makes the reading
    chart-specific rather than a lookup on the group name — plus the locked verdict, the prominence
    derived from it, and the occurrence count as evidence.
    """
    balance = _balance(chart)
    ten_gods_by_element = balance.get("tenGods") or {}
    verdicts = balance.get("tenGodStrength") or {}
    counts = balance.get("tenGodCounts") or {}
    element_by_group = {group_vi: element for element, group_vi in ten_gods_by_element.items()}

    out: dict[str, dict] = {}
    for group_id in GROUP_ORDER:
        group_vi = GROUP_VI_BY_ID[group_id]
        verdict = verdicts.get(group_vi) or {}
        prominence = _prominence_of(verdict)
        out[group_id] = {
            "statesVersion": STATES_VERSION,
            "groupId": group_id,
            "groupVi": group_vi,
            "shortVi": GROUP_SHORT_VI[group_id],
            "humanVi": GROUP_HUMAN_VI[group_id],
            "element": verdict.get("element") or element_by_group.get(group_vi, ""),
            "prominence": prominence,
            "prominenceVi": PROMINENCE_LABELS[prominence]["vi"],
            "strengthVerdict": verdict.get("verdict", ""),
            "strengthVerdictVi": verdict.get("verdictVi", ""),
            "seasonalState": verdict.get("seasonalState", ""),
            "seasonalStateVi": verdict.get("seasonalStateVi", ""),
            "thauCan": _gate_passed(verdict, "THAU_CAN"),
            "thongCan": _gate_passed(verdict, "THONG_CAN"),
            "dacLenh": _gate_passed(verdict, "DAC_LENH"),
            "gatesPassed": verdict.get("gatesPassed", 0),
            "gates": _gate_details(verdict),
            # Evidence, never an input to the state above.
            "occurrenceCount": counts.get(group_vi, verdict.get("occurrenceCount", 0)),
            "strengthRuleId": verdict.get("strengthRuleId", ""),
        }
    return out


# --- The exact ten gods --------------------------------------------------------------------------


def visible_ten_gods(chart: dict) -> dict[str, dict]:
    """The **exact** thập thần visible in the tứ trụ's thiên can, keyed by canonical id.

    §11 is explicit that the ten exact gods are the core of the reading and must not be shown as an
    undifferentiated list, and :mod:`fate_reader.ten_gods` is equally explicit that ``Chính Tài`` and
    ``Thiên Tài`` are two different facts sharing one group. So the group states above are not
    enough: a reading also has to know which *exact* gods this person actually carries in the open.

    Only visible stems are considered, and the day stem is excluded — a thập thần is a relation *to*
    the day master, so the day master is not a Tỷ Kiên of itself. Each entry records which pillars
    the god appears in, because "Thất Sát ở trụ giờ" and "Thất Sát ở trụ năm" are different readings
    and the pillar is already a canonical fact.
    """
    balance = _balance(chart)
    day_stem = (balance.get("dayMaster") or {}).get("can") or ""
    if not day_stem:
        raise BaziStateError("BAZI_STATE_ERROR: chart has no day master stem")

    out: dict[str, dict] = {}
    pillars = (chart or {}).get("pillars") or []
    for position, pillar in enumerate(pillars):
        if position == 2:  # the day pillar's own stem is the day master
            continue
        stem = pillar.get("can")
        if not stem:
            continue
        ten_god_id = _ten_gods.lookup(day_stem, stem)
        display = _ten_gods.LABELS[ten_god_id]
        entry = out.setdefault(
            ten_god_id,
            {
                "statesVersion": STATES_VERSION,
                "tenGodId": ten_god_id,
                "tenGodVi": display["vi"],
                "groupId": display["group"],
                "groupVi": display["groupVi"],
                "stems": [],
                "pillars": [],
                "ruleset": _ten_gods.RULESET_VERSION,
            },
        )
        entry["stems"].append(stem)
        entry["pillars"].append(pillar.get("label", ""))
    return out


# --- The five elements ---------------------------------------------------------------------------


def _presence_of(count: int, total: int, prominence: str) -> str:
    """An element's presence as a state, from its share of the tứ trụ and its group's prominence.

    Deliberately **not** a count rendered with strength vocabulary — that is the exact defect
    :mod:`fate_reader.strength` was written to end. The share decides *presence* (how much of the
    chart is made of this element), and the locked prominence decides whether that presence is
    actually doing anything. An element can be numerous and mờ nhạt, and this says so.
    """
    if count <= 0:
        return "ABSENT"
    share = count / (total or 1)
    if share >= 0.30 and prominence in ("PROMINENT", "PRESENT"):
        return "ABUNDANT"
    if share <= 0.10 or prominence == "WEAKLY_EXPRESSED":
        return "THIN"
    return "SUPPORTED"


def element_states(chart: dict) -> dict[str, dict]:
    """The five hành as states, each **in relation to the day master** rather than as a tally.

    §9 forbids "you have 3 Fire therefore Fire is strong", so every entry names the element's role
    (its thập thần group on this chart), the locked seasonal state, whether it is rooted and visible,
    and only then its count — as evidence.
    """
    balance = _balance(chart)
    counts = balance.get("counts") or {}
    ten_gods_by_element = balance.get("tenGods") or {}
    groups = ten_god_group_states(chart)
    day_element = (balance.get("dayMaster") or {}).get("element", "")
    total = sum(counts.values()) or 1

    out: dict[str, dict] = {}
    for element in _strength.ELEMENTS:
        group_vi = ten_gods_by_element.get(element, "")
        group_id = GROUP_ID_BY_VI.get(group_vi, "")
        group = groups.get(group_id, {})
        count = int(counts.get(element, 0))
        presence = _presence_of(count, total, group.get("prominence", "WEAKLY_EXPRESSED"))
        out[element] = {
            "statesVersion": STATES_VERSION,
            "element": element,
            "isDayMasterElement": element == day_element,
            "groupId": group_id,
            "groupVi": group_vi,
            "roleVi": GROUP_HUMAN_VI.get(group_id, ""),
            "presence": presence,
            "presenceVi": ELEMENT_PRESENCE_LABELS[presence]["vi"],
            "prominence": group.get("prominence", ""),
            "seasonalState": group.get("seasonalState", ""),
            "seasonalStateVi": group.get("seasonalStateVi", ""),
            "thauCan": group.get("thauCan", False),
            "thongCan": group.get("thongCan", False),
            # Evidence. Never the thing a rule matches on.
            "occurrenceCount": count,
        }
    return out


# --- Structure, and the Dụng Thần gate -----------------------------------------------------------


def structure_state(chart: dict) -> dict:
    """*Cấu trúc nổi bật* — the prominent groups, and an explicit statement that it is not a 格局.

    §15 requires an audit before any structure claim: if a deterministic 格局 engine exists, use it;
    if not, do **not** let anything assign one. The audit is in :func:`engine_audit` and its answer
    is that no 格局 determination exists anywhere in this codebase. So this reports what *is*
    deterministic — which thập thần groups are prominent — under a name that cannot be mistaken for
    a classical structure, and stamps ``STRUCTURE_NOT_CLASSICAL`` into its own payload so a
    downstream layer cannot quietly promote it.
    """
    groups = ten_god_group_states(chart)
    prominent = [gid for gid in GROUP_ORDER if groups[gid]["prominence"] == "PROMINENT"]
    present = [gid for gid in GROUP_ORDER if groups[gid]["prominence"] == "PRESENT"]
    absent = [gid for gid in GROUP_ORDER if groups[gid]["prominence"] == "ABSENT_OR_MINIMAL"]
    lead = prominent or present
    return {
        "statesVersion": STATES_VERSION,
        "kind": STRUCTURE_NOT_CLASSICAL,
        "isClassicalStructure": False,
        "prominentGroups": tuple(prominent),
        "presentGroups": tuple(present),
        "absentGroups": tuple(absent),
        "leadGroups": tuple(lead[:2]),
        "labelVi": "Cấu trúc nổi bật",
        "noteVi": (
            "Đây là các nhóm thập thần nổi rõ theo bộ quy tắc mạnh yếu đã khóa, "
            "không phải một cách cục theo nghĩa cổ điển."
        ),
    }


def dung_than_audit(chart: dict | None = None) -> dict:
    """Audit the engine for a Dụng Thần method, and report the gate. Always the same answer here.

    §10 makes this the one area that must be audited *before* interpretation is enabled, and names
    the questions. They are answered below against the code as it stands, and the answers are carried
    in the payload rather than in a commit message so that anything rendering the gate can show why:

    * **Does the engine calculate Dụng Thần?** No. Nothing in :mod:`fate_reader` computes a dụng
      thần, a hỷ thần or a kỵ thần.
    * **Which method?** None. There is no balancing implementation, no 调候 (điều hậu) seasonal
      adjustment and no 格局-based selection.
    * **Are incompatible methods mixed?** No — there is nothing to mix. That is worth stating: the
      failure mode this question guards against is two half-methods averaged into a confident answer.
    * **Is there a deterministic canonical implementation?** No.

    So the verdict is :data:`DUNG_THAN_NOT_READY`, and **no Dụng/Hỷ/Kỵ conclusion is published in
    V1**. The brief is equally clear that this must not block the rest, so nothing else in this
    module or in the interpretation layer reads this function's result as a precondition.
    """
    return {
        "statesVersion": STATES_VERSION,
        "verdict": DUNG_THAN_NOT_READY,
        "published": False,
        "questions": (
            {
                "q": "Engine có tính Dụng Thần không?",
                "a": "Không. Không có hàm, hằng số hay bảng nào trong fate_reader tính dụng thần, "
                "hỷ thần hoặc kỵ thần.",
            },
            {
                "q": "Theo phương pháp nào?",
                "a": "Không có. Không có cân bằng mạnh yếu để chọn dụng thần, không có điều hậu "
                "(调候), không có chọn theo cách cục (格局).",
            },
            {
                "q": "Có trộn nhiều phương pháp không tương thích không?",
                "a": "Không — không có phương pháp nào để trộn. Ghi lại vì đây chính là kiểu sai "
                "mà câu hỏi này canh: hai nửa phương pháp ghép thành một kết luận chắc chắn.",
            },
            {
                "q": "Có bản cài đặt canonical, tất định không?",
                "a": "Không.",
            },
        ),
        "labelVi": "Dụng Thần — chưa đủ điều kiện công bố",
        "noteVi": (
            "Bản đọc này không kết luận dụng thần / hỷ thần / kỵ thần. Engine hiện chưa có một "
            "phương pháp tất định cho phần đó, và một kết luận dụng thần đoán ra thì tệ hơn là "
            "không có. Các phần còn lại của lá Bát Tự vẫn đọc bình thường."
        ),
    }


def engine_audit() -> dict:
    """What this deployment's Bát Tự engine deterministically supports, as data.

    Written as a payload rather than as prose in a document because two of the three consumers are
    checks: the interpretation layer asserts against it before it will publish a family of rules, and
    ``check_fate_reader_bazi.py`` asserts that a capability nobody implemented has not quietly
    appeared behind a rule that claims it.
    """
    return {
        "statesVersion": STATES_VERSION,
        "fourPillars": True,
        "dayMaster": True,
        "hiddenStems": True,
        "tenGodsCanonical": _ten_gods.RULESET_VERSION,
        "strengthCanonical": _strength.RULESET_VERSION,
        "seasonalStates": True,
        "elementInventory": True,
        "baziLuckPillars": True,
        # The two that do not exist, named so that "not implemented" is a fact in the payload rather
        # than an absence someone has to notice.
        "dungThan": False,
        "classicalStructure": False,
        "baziAnnualPillar": False,
    }


def bazi_states(chart: dict) -> dict:
    """Every Bát Tự technical state for one chart, in one payload.

    This is what the interpretation layer receives. It is a pure function of the chart, so the same
    chart always yields the same states, and a rule can be traced to the state it fired on.
    """
    return {
        "statesVersion": STATES_VERSION,
        "dayMaster": day_master_state(chart),
        "groups": ten_god_group_states(chart),
        "visibleTenGods": visible_ten_gods(chart),
        "elements": element_states(chart),
        "structure": structure_state(chart),
        "dungThan": dung_than_audit(chart),
        "audit": engine_audit(),
    }
