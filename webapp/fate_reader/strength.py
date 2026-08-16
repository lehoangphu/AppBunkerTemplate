"""The canonical strength ruleset — the only place the words *vượng* and *nhược* may come from.

**Why this module exists.** The engine held two different quantities and printed one of them using
the other's vocabulary. ``elementBalance.counts`` is an **inventory**: it answers how many characters
of each element the tứ trụ holds, and the summary card said so in as many words ("Cột đếm là bảng
kiểm kê"). Then, further down the same reading, the engine emitted:

    Tỷ Kiếp vượng (Mộc = 4) đi kèm Tài nhược (Thổ = 2)

That sentence was produced by ``4 >= 2 * 2``. Nothing else. No nguyệt lệnh, no thông căn, no tàng
can, no seasonal state — a **count**, compared against another count, rendered with the vocabulary of
**strength**. The reader cannot tell the difference, because the two words look like the output of a
calculation that was never run.

The complaint that produced this module put it exactly right: it does not assert that "Tỷ Kiếp
vượng / Tài nhược" is the *wrong* answer on that chart. It asserts that **the pipeline never proved
it**. Those are different failures with the same fix:

    element_occurrence_count   ≠   ten_god_strength
    ten_god_occurrence_count   ≠   day_master_strength

A count is evidence. A strength is a verdict. A verdict needs a rule, the rule needs an identity, and
the identity has to travel with the verdict all the way to the page — otherwise a later reader (or a
later maintainer) has no way to ask which rule produced the word.

**So: no strength word without a rule id.** :func:`word` is the only way to obtain "vượng" or
"nhược", and it refuses any verdict that is not stamped with one of :data:`RULE_IDS`, carrying its
gates and its evidence. A caller that wants the word must hold a verdict this module built; a caller
that only has a count cannot get the word at all. That is the whole design.

**The rule, and why this one.**

Two layers, each parameter-free and each read off a standard table rather than a weighting anyone
could argue about:

1. **Seasonal state (vượng · tướng · hưu · tù · tử).** The classical five-phase state of every
   element under the month branch's element. Twenty-five cells, materialised in
   :data:`SEASONAL_TABLE`, re-derived independently by :func:`derive_seasonal_state` and verified at
   import. This is the "seasonal strength" the pipeline was accused of not computing — it now does,
   and it prints it.

2. **Three gates.** A verdict is the number of gates a subject passes, and each gate is a *boolean
   fact* about the chart, never a weight:

   ============  ================================================================================
   Day master    ``DAC_LENH`` seasonal state is vượng/tướng · ``DAC_DIA`` thông căn — the day
                 stem's element is among the tàng can of some branch · ``DAC_THE`` another thiên
                 can of the tứ trụ is Tỷ Kiếp or Ấn to it
   Ten god       ``DAC_LENH`` as above, for that relation's element · ``THAU_CAN`` the element is
                 present in the thiên can of the tứ trụ, the day stem excluded (a thập thần is a
                 relation *to* the day master, so the day master is not a Tỷ Kiên of itself) ·
                 ``THONG_CAN`` the element is present in the tàng can of the four địa chi
   ============  ================================================================================

   3 gates → ``STRONG`` (vượng) · 2 → ``LEANING_STRONG`` (thiên vượng) · 1 → ``LEANING_WEAK``
   (thiên nhược) · 0 → ``WEAK`` (nhược). An element with no occurrence at all is ``ABSENT``
   (khuyết), which is a different statement from weak and must not be softened into one.

**Deliberately not a score.** ``tuvi.py`` already recorded — before this module existed — why the
obvious repair was rejected: weighting tàng can and pillar position needs at least four contested
parameters, and on the chart that raised this, Kim and Thổ come from the same two Tỵ, so their ratio
swings from 5.5× to 2.07× on the residual-khí weight alone. A number computed that way tracks the
parameter set, not the chart. Booleans over standard tables cannot do that: two readers of the same
chart get the same gates, and every gate is printable as a sentence the reader can check.

**Four gradings, not two, on purpose.** "Vượng" and "nhược" alone force a coin-flip on the 2-gate and
1-gate charts, which are the majority. ``thiên vượng`` / ``thiên nhược`` say what the evidence
actually supports — leaning, not settled — and the evidence list says which gate failed.

**What this module does not claim.** The month-branch element is taken as the season's ruler, so the
four Thổ months (Sửu, Thìn, Mùi, Tuất) put Thổ at vượng. The tứ-quý treatment, where those months are
read as the tail of the preceding season, is a real school and this ruleset does not implement it —
so it is written down in :data:`RULESET_SOURCE` rather than left as an unstated assumption. A
correction ships as ``BAZI_STRENGTH_CANONICAL_v1.1``, never as an edit here.
"""

from __future__ import annotations

#: The ruleset identity. Every strength word this module hands out belongs to this version.
RULESET_VERSION = "BAZI_STRENGTH_CANONICAL_v1.0"

#: ``LOCKED`` means the tables and the gate definitions are frozen: a change ships as a new version.
RULESET_STATUS = "LOCKED"

#: The two rule ids a verdict may be stamped with. A verdict carrying anything else is not a verdict.
DAY_MASTER_RULE_ID = f"{RULESET_VERSION}/DAY_MASTER"
TEN_GOD_RULE_ID = f"{RULESET_VERSION}/TEN_GOD"
RULE_IDS = (DAY_MASTER_RULE_ID, TEN_GOD_RULE_ID)

#: Where the rule comes from, what it decides, and what it explicitly does not decide. Carried with
#: the data rather than kept in a commit message, so anything that renders a verdict can show its
#: provenance — that is the entire point of the module.
RULESET_SOURCE = {
    "rule": (
        "Mạnh yếu = số cửa (gate) mà đối tượng qua được, mỗi cửa là một dữ kiện đúng/sai đọc thẳng "
        "từ bảng chuẩn: đắc lệnh (trạng thái mùa theo nguyệt lệnh), đắc địa/thông căn (tàng can "
        "trong địa chi), đắc thế/thấu can (thiên can trợ)."
    ),
    "seasonal": (
        "Vòng vượng-tướng-hưu-tù-tử: hành cùng hành với nguyệt lệnh là vượng; hành được nguyệt "
        "lệnh sinh là tướng; hành sinh nguyệt lệnh là hưu; hành khắc nguyệt lệnh là tù; hành bị "
        "nguyệt lệnh khắc là tử. 25 ô, liệt kê đủ trong SEASONAL_TABLE."
    ),
    "grading": (
        "3 cửa = vượng; 2 cửa = thiên vượng; 1 cửa = thiên nhược; 0 cửa = nhược; hành không xuất "
        "hiện lần nào = khuyết (khác với nhược, không được đọc gộp)."
    ),
    "notCounted": (
        "Số đếm chữ (element_occurrence_count, ten_god_occurrence_count) KHÔNG phải là đầu vào của "
        "bất kỳ cửa nào và không bao giờ tự sinh ra chữ vượng/nhược. Nó chỉ đi kèm phán định như "
        "dữ kiện tham chiếu."
    ),
    "notImplemented": (
        "Nguyệt lệnh lấy theo hành của địa chi tháng, nên bốn tháng Thổ (Sửu, Thìn, Mùi, Tuất) cho "
        "Thổ vượng. Cách đọc tứ quý (coi bốn tháng đó là phần đuôi của mùa trước) là một trường "
        "phái có thật và bộ quy tắc này KHÔNG áp dụng. Bộ quy tắc cũng không cân tàng can theo bản "
        "khí/trung khí/dư khí, không cân vị trí trụ, và không xét hợp/xung/hóa của địa chi."
    ),
    "verification": (
        "Pass 1 bảng mùa liệt kê đủ 25 ô; Pass 2 dựng lại toàn bộ bằng derive_seasonal_state() từ "
        "sinh/khắc, độc lập với bảng; Pass 3 đối chiếu bảng hành/tàng can với tuvi.py; Pass 4 "
        "khóa. verify_tables() chạy ở import và trong check_fate_reader.py."
    ),
    "seasonalCells": 25,
}

# --- Vocabulary ----------------------------------------------------------------------------------
#
# Ids, not Vietnamese strings, for the same reason ten_gods.py keys on INDIRECT_WEALTH: a display
# name is a rendering of a fact, so translating or re-toning it must not be able to change what it
# means — and, here, must not be able to smuggle the word in without the fact behind it.

#: The five seasonal states, strongest first.
SEASONAL_STATE_IDS = ("PROSPEROUS", "SUPPORTED", "RESTING", "TRAPPED", "DEAD")

#: Display for each seasonal state.
SEASONAL_LABELS: dict[str, dict[str, str]] = {
    "PROSPEROUS": {"vi": "vượng", "zh": "旺", "en": "prosperous"},
    "SUPPORTED": {"vi": "tướng", "zh": "相", "en": "supported"},
    "RESTING": {"vi": "hưu", "zh": "休", "en": "resting"},
    "TRAPPED": {"vi": "tù", "zh": "囚", "en": "trapped"},
    "DEAD": {"vi": "tử", "zh": "死", "en": "dead"},
}

#: The seasonal states that pass the đắc lệnh gate. Written once, read by both subjects.
FAVOURABLE_SEASONAL_STATES = ("PROSPEROUS", "SUPPORTED")

#: The strength verdicts, strongest first. ``ABSENT`` is not the bottom of the scale — it is off it.
STRENGTH_IDS = ("STRONG", "LEANING_STRONG", "LEANING_WEAK", "WEAK", "ABSENT")

#: Display for each verdict. **These strings are the controlled vocabulary**: "vượng" and "nhược"
#: exist in the engine here and, apart from the seasonal states above, nowhere else.
STRENGTH_LABELS: dict[str, dict[str, str]] = {
    "STRONG": {"vi": "vượng", "zh": "旺", "en": "strong"},
    "LEANING_STRONG": {"vi": "thiên vượng", "zh": "偏旺", "en": "leaning strong"},
    "LEANING_WEAK": {"vi": "thiên nhược", "zh": "偏弱", "en": "leaning weak"},
    "WEAK": {"vi": "nhược", "zh": "弱", "en": "weak"},
    "ABSENT": {"vi": "khuyết", "zh": "缺", "en": "absent"},
}

#: Rank on the strength scale, for comparing two subjects. ``ABSENT`` ranks with ``WEAK`` because a
#: relation that is missing is at least as short as one that is merely weak — but it keeps its own
#: id so a reading can never write "yếu" where the honest word is "không có".
STRENGTH_RANK = {"STRONG": 3, "LEANING_STRONG": 2, "LEANING_WEAK": 1, "WEAK": 0, "ABSENT": 0}

#: How many gates produce which verdict. The whole grading, in one readable line.
VERDICT_BY_GATES = {3: "STRONG", 2: "LEANING_STRONG", 1: "LEANING_WEAK", 0: "WEAK"}

#: The gates of each subject, in the order they are evaluated and printed.
DAY_MASTER_GATES = ("DAC_LENH", "DAC_DIA", "DAC_THE")
TEN_GOD_GATES = ("DAC_LENH", "THAU_CAN", "THONG_CAN")

#: What each gate asks, in one plain line — printed beside the answer so the verdict is auditable
#: without this file open.
GATE_QUESTION = {
    "DAC_LENH": "đắc lệnh: nguyệt lệnh có đưa hành này vào trạng thái vượng hoặc tướng không",
    "DAC_DIA": "đắc địa (thông căn): nhật can có gốc trong tàng can của địa chi nào không",
    "DAC_THE": "đắc thế: trong tứ trụ có thiên can nào khác là Tỷ Kiếp hoặc Ấn của nhật chủ không",
    "THAU_CAN": "thấu can: hành này có mặt trong thiên can của tứ trụ không (trừ chính nhật can)",
    "THONG_CAN": "thông căn: hành này có mặt trong tàng can của bốn địa chi không",
}

#: A short name for each gate, for a chip in the summary card. The browser renders the verdict *and*
#: its gates — a derivation that exists only in the prompt is still invisible to the person reading
#: the report, which is half of what was wrong.
GATE_LABEL = {
    "DAC_LENH": {"vi": "Đắc lệnh", "en": "Season"},
    "DAC_DIA": {"vi": "Đắc địa", "en": "Root"},
    "DAC_THE": {"vi": "Đắc thế", "en": "Support"},
    "THAU_CAN": {"vi": "Thấu can", "en": "In stems"},
    "THONG_CAN": {"vi": "Thông căn", "en": "Rooted"},
}

# --- Tables ---------------------------------------------------------------------------------------
#
# Duplicated from tuvi.py on purpose, exactly as ten_gods.py duplicates the stems: this module must
# be able to verify itself without borrowing the data it is checking. check_fate_reader.py asserts
# the two copies agree, so a drift is a failed check rather than a silently different verdict.

#: The five elements, in the app's canonical order.
ELEMENTS = ("Kim", "Mộc", "Thủy", "Hỏa", "Thổ")

#: The ten thiên can and their elements, by index.
CAN = ("Giáp", "Ất", "Bính", "Đinh", "Mậu", "Kỷ", "Canh", "Tân", "Nhâm", "Quý")
CAN_ELEMENT = ("Mộc", "Mộc", "Hỏa", "Hỏa", "Thổ", "Thổ", "Kim", "Kim", "Thủy", "Thủy")

#: The twelve địa chi and their elements, by index.
CHI = ("Tý", "Sửu", "Dần", "Mão", "Thìn", "Tỵ", "Ngọ", "Mùi", "Thân", "Dậu", "Tuất", "Hợi")
CHI_ELEMENT = (
    "Thủy", "Thổ", "Mộc", "Mộc", "Thổ", "Hỏa", "Hỏa", "Thổ", "Kim", "Kim", "Thổ", "Thủy",
)

#: Tàng can — the hidden stems of each chi, principal (bản khí) first.
TANG_CAN: dict[int, tuple[int, ...]] = {
    0: (9,), 1: (5, 9, 7), 2: (0, 2, 4), 3: (1,), 4: (4, 1, 9), 5: (2, 4, 6),
    6: (3, 5), 7: (5, 3, 1), 8: (6, 8, 4), 9: (7,), 10: (4, 7, 3), 11: (8, 0),
}

#: Sinh and khắc, used only by :func:`derive_seasonal_state` — the independent route — so the table
#: below is never checked against something derived from itself.
_SINH = {"Mộc": "Hỏa", "Hỏa": "Thổ", "Thổ": "Kim", "Kim": "Thủy", "Thủy": "Mộc"}
_KHAC = {"Mộc": "Thổ", "Thổ": "Thủy", "Thủy": "Hỏa", "Hỏa": "Kim", "Kim": "Mộc"}

#: **The seasonal table.** ``SEASONAL_TABLE[nguyệt lệnh element][element] -> seasonal state id``.
#: All 25 combinations, written out, for the same reason the thập thần table is: a rule that exists
#: only as code is a rule nobody has read, and a wrong cell should show up in a diff.
SEASONAL_TABLE: dict[str, dict[str, str]] = {
    "Mộc": {
        "Mộc": "PROSPEROUS",   # cùng hành với nguyệt lệnh
        "Hỏa": "SUPPORTED",    # được nguyệt lệnh sinh
        "Thủy": "RESTING",     # sinh nguyệt lệnh, đã dốc sức
        "Kim": "TRAPPED",      # khắc nguyệt lệnh, bị giam
        "Thổ": "DEAD",         # bị nguyệt lệnh khắc
    },
    "Hỏa": {
        "Hỏa": "PROSPEROUS",
        "Thổ": "SUPPORTED",
        "Mộc": "RESTING",
        "Thủy": "TRAPPED",
        "Kim": "DEAD",
    },
    "Thổ": {
        "Thổ": "PROSPEROUS",
        "Kim": "SUPPORTED",
        "Hỏa": "RESTING",
        "Mộc": "TRAPPED",
        "Thủy": "DEAD",
    },
    "Kim": {
        "Kim": "PROSPEROUS",
        "Thủy": "SUPPORTED",
        "Thổ": "RESTING",
        "Hỏa": "TRAPPED",
        "Mộc": "DEAD",
    },
    "Thủy": {
        "Thủy": "PROSPEROUS",
        "Mộc": "SUPPORTED",
        "Kim": "RESTING",
        "Thổ": "TRAPPED",
        "Hỏa": "DEAD",
    },
}


class StrengthRuleError(RuntimeError):
    """A strength word was asked for without a traceable verdict behind it.

    Raised rather than defaulted, and raised rather than degraded to a softer word. The failure this
    module exists to prevent is a confident label with no derivation, so a missing derivation must
    stop the caller instead of quietly producing the label anyway.
    """


# --- The seasonal layer ---------------------------------------------------------------------------


def derive_seasonal_state(month_element: str, element: str) -> str:
    """Re-derive one cell of :data:`SEASONAL_TABLE` from sinh/khắc, touching the table not at all.

    The independent verification route, kept beside the table it verifies so the two cannot drift
    apart. Production reads the table, so what ships is what was reviewed.
    """
    if month_element not in _SINH or element not in _SINH:
        raise StrengthRuleError(
            f"STRENGTH_RULE_ERROR: unknown element in seasonal derivation: "
            f"{month_element!r} / {element!r}"
        )
    if element == month_element:
        return "PROSPEROUS"
    if _SINH[month_element] == element:
        return "SUPPORTED"
    if _SINH[element] == month_element:
        return "RESTING"
    if _KHAC[element] == month_element:
        return "TRAPPED"
    return "DEAD"


def seasonal_state(month_element: str, element: str) -> str:
    """The locked seasonal state of ``element`` under a month ruled by ``month_element``."""
    try:
        return SEASONAL_TABLE[month_element][element]
    except KeyError:  # pragma: no cover — verify_tables() makes this unreachable
        raise StrengthRuleError(
            f"STRENGTH_RULE_ERROR: no seasonal cell for ({month_element}, {element}) "
            f"in {RULESET_VERSION}"
        ) from None


def seasonal_label(state_id: str, lang: str = "vi") -> str:
    """The display name of a seasonal state. Display only — never a key."""
    entry = SEASONAL_LABELS.get(state_id)
    if not entry:
        raise StrengthRuleError(f"STRENGTH_RULE_ERROR: unknown seasonal state: {state_id!r}")
    return entry.get(lang) or entry["vi"]


# --- Verdicts -------------------------------------------------------------------------------------


def _gate(gate_id: str, passed: bool, evidence: str, kind: str, items: list | None = None) -> dict:
    """One gate as it travels: what was asked, the answer, the evidence sentence, and its tokens.

    ``evidence`` is for the prompt, which reads Vietnamese anyway. ``kind``/``items`` are for the
    browser, which has to say the same thing in English without translating a whole sentence.
    """
    return {
        "id": gate_id,
        "label": GATE_LABEL[gate_id]["vi"],
        "labelEn": GATE_LABEL[gate_id]["en"],
        "question": GATE_QUESTION[gate_id],
        "passed": bool(passed),
        "evidence": evidence,
        "kind": kind,
        "items": items or [],
    }


def _verdict(
    *,
    rule_id: str,
    subject: str,
    element: str,
    state_id: str,
    gates: list[dict],
    occurrence_count: int,
    absent: bool = False,
) -> dict:
    """Assemble a verdict, stamped with the rule that produced it.

    Nothing outside this module builds one of these, and :func:`word` refuses anything that did not
    come from here — which is how "no strength word without a rule id" is enforced rather than
    merely documented.
    """
    passed = [g for g in gates if g["passed"]]
    verdict_id = "ABSENT" if absent else VERDICT_BY_GATES[len(passed)]
    return {
        "subject": subject,
        "element": element,
        "verdict": verdict_id,
        "verdictVi": STRENGTH_LABELS[verdict_id]["vi"],
        "verdictEn": STRENGTH_LABELS[verdict_id]["en"],
        "rank": STRENGTH_RANK[verdict_id],
        "seasonalState": state_id,
        "seasonalStateVi": SEASONAL_LABELS[state_id]["vi"],
        "seasonalStateEn": SEASONAL_LABELS[state_id]["en"],
        "gates": gates,
        "gatesPassed": len(passed),
        "gatesTotal": len(gates),
        # Carried so a reader can see the count *beside* the verdict and check for themselves that
        # the verdict did not come from it. It is not an input to any gate.
        "occurrenceCount": int(occurrence_count),
        "strengthRuleId": rule_id,
        "ruleset": RULESET_VERSION,
        "rulesetStatus": RULESET_STATUS,
    }


def assert_traceable(verdict: dict | None) -> dict:
    """Raise unless ``verdict`` is a verdict this ruleset produced, with its working attached.

    Four things must be true, because four different ways of losing the derivation have to be
    excluded: a known rule id, a known verdict id, at least one gate, and a seasonal state. A dict
    that merely *contains* the word "vượng" satisfies none of them.
    """
    if not isinstance(verdict, dict):
        raise StrengthRuleError(
            "STRENGTH_RULE_ERROR: chữ mạnh/yếu chỉ được sinh từ một phán định của "
            f"{RULESET_VERSION}, không được suy từ số đếm"
        )
    rule_id = verdict.get("strengthRuleId")
    if rule_id not in RULE_IDS:
        raise StrengthRuleError(
            f"STRENGTH_RULE_ERROR: phán định thiếu strength_rule_id hợp lệ (đang là {rule_id!r})"
        )
    if verdict.get("verdict") not in STRENGTH_IDS:
        raise StrengthRuleError(
            f"STRENGTH_RULE_ERROR: verdict lạ: {verdict.get('verdict')!r}"
        )
    if not verdict.get("gates"):
        raise StrengthRuleError(
            f"STRENGTH_RULE_ERROR: phán định {verdict.get('verdict')!r} không kèm cửa nào — "
            "không truy vết được"
        )
    if verdict.get("seasonalState") not in SEASONAL_STATE_IDS:
        raise StrengthRuleError(
            f"STRENGTH_RULE_ERROR: phán định thiếu trạng thái mùa: {verdict.get('seasonalState')!r}"
        )
    return verdict


def word(verdict: dict | None, lang: str = "vi") -> str:
    """**The only way to obtain "vượng" or "nhược".**

    Every caller that wants the word must hold a verdict built here, so a count can never reach the
    page wearing the vocabulary of a calculation. Callers that only have a tally get an exception,
    which is the intended outcome.
    """
    assert_traceable(verdict)
    entry = STRENGTH_LABELS[verdict["verdict"]]
    return entry.get(lang) or entry["vi"]


def trace_lines(verdict: dict) -> list[str]:
    """The verdict's working, one line per gate — what the report must show, not just carry.

    A verdict whose derivation is computed and then dropped before rendering is the traceability
    half of this defect, so the trace is a first-class output rather than a debug aid.
    """
    assert_traceable(verdict)
    lines = [
        f"trạng thái mùa: {verdict['seasonalStateVi']} "
        f"({verdict['element']} dưới nguyệt lệnh)",
    ]
    for gate in verdict["gates"]:
        mark = "đạt" if gate["passed"] else "không đạt"
        lines.append(f"{gate['id']} — {mark}: {gate['evidence']}")
    lines.append(
        f"{verdict['gatesPassed']}/{verdict['gatesTotal']} cửa → {verdict['verdictVi']} "
        f"[{verdict['verdict']}] theo {verdict['strengthRuleId']}"
    )
    return lines


def summary_text(verdict: dict) -> str:
    """One sentence carrying the verdict *and* its rule id — the shape prose may quote."""
    assert_traceable(verdict)
    reasons = "; ".join(
        f"{g['id']} {'đạt' if g['passed'] else 'không đạt'} ({g['evidence']})"
        for g in verdict["gates"]
    )
    return (
        f"{verdict['verdictVi']} [{verdict['verdict']}] — {verdict['gatesPassed']}/"
        f"{verdict['gatesTotal']} cửa: {reasons}. Quy tắc: {verdict['strengthRuleId']}"
    )


# --- The two subjects -----------------------------------------------------------------------------


def _pillar_stems(pillars: list[dict]) -> list[tuple[int, str]]:
    """``[(can index, pillar label)]`` for the tứ trụ, tolerant of a short list."""
    out = []
    for pillar in pillars:
        try:
            out.append((int(pillar["canIndex"]) % 10, str(pillar.get("label") or "")))
        except (KeyError, TypeError, ValueError):
            continue
    return out


def _roots_of(pillars: list[dict], element: str) -> list[dict]:
    """Every branch whose tàng can carries ``element`` — the thông căn trace, as structured items.

    Structured rather than a sentence because the summary card has to render this in English too,
    and the app's rule for that is settled: collect the *tokens* and let the card compose its own
    sentence. Handing a whole Vietnamese sentence to the translator is what once rendered Mão as
    "Rabbit" while the chips beside it said "Cat".
    """
    found = []
    for pillar in pillars:
        try:
            chi = int(pillar["chiIndex"]) % 12
        except (KeyError, TypeError, ValueError):
            continue
        hidden = [CAN[h] for h in TANG_CAN[chi] if CAN_ELEMENT[h] == element]
        if hidden:
            found.append(
                {"branch": CHI[chi], "pillar": str(pillar.get("label") or ""), "stems": hidden}
            )
    return found


def _roots_text(roots: list[dict]) -> str:
    return ", ".join(f"{r['branch']} ({r['pillar']}) tàng {'/'.join(r['stems'])}" for r in roots)


def _stems_text(stems: list[dict]) -> str:
    return ", ".join(
        f"{s['can']} ({s['pillar']})" + (f" — {s['relation']}" if s.get("relation") else "")
        for s in stems
    )


def day_master_strength(pillars: list[dict], occurrence_count: int = 0) -> dict:
    """The day master's strength, by the three gates, with every gate's evidence attached.

    ``occurrence_count`` is the tally of the day master's element and is carried for reference only —
    it is not read by any gate. That separation is the point of the module.
    """
    if len(pillars) < 3:
        return {}
    day_can = int(pillars[2]["canIndex"]) % 10
    element = CAN_ELEMENT[day_can]
    month_chi = int(pillars[1]["chiIndex"]) % 12
    month_element = CHI_ELEMENT[month_chi]
    state = seasonal_state(month_element, element)

    roots = _roots_of(pillars, element)
    helpers = []
    for index, (can, label) in enumerate(_pillar_stems(pillars)):
        if index == 2:  # the day stem is the subject, not its own support
            continue
        other = CAN_ELEMENT[can]
        if other == element:
            helpers.append({"can": CAN[can], "pillar": label, "relation": "Tỷ Kiếp"})
        elif _SINH[other] == element:
            helpers.append({"can": CAN[can], "pillar": label, "relation": "Ấn"})

    gates = [
        _gate(
            "DAC_LENH",
            state in FAVOURABLE_SEASONAL_STATES,
            f"nguyệt lệnh {CHI[month_chi]} (hành {month_element}) → {element} ở trạng thái "
            f"{SEASONAL_LABELS[state]['vi']}",
            "SEASON",
        ),
        _gate(
            "DAC_DIA",
            bool(roots),
            ("có gốc tại " + _roots_text(roots)) if roots
            else f"{CAN[day_can]} không có gốc trong bốn địa chi",
            "ROOT",
            roots,
        ),
        _gate(
            "DAC_THE",
            bool(helpers),
            ("thiên can trợ: " + _stems_text(helpers)) if helpers
            else "không thiên can nào khác trong tứ trụ là Tỷ Kiếp hay Ấn",
            "STEM",
            helpers,
        ),
    ]
    verdict = _verdict(
        rule_id=DAY_MASTER_RULE_ID,
        subject="dayMaster",
        element=element,
        state_id=state,
        gates=gates,
        occurrence_count=occurrence_count,
    )
    verdict["can"] = CAN[day_can]
    verdict["monthBranch"] = CHI[month_chi]
    verdict["monthElement"] = month_element
    return verdict


def ten_god_strength(
    pillars: list[dict],
    ten_gods_by_element: dict[str, str],
    occurrence_counts: dict[str, int] | None = None,
) -> dict[str, dict]:
    """Every thập thần group's strength, keyed by the group's Vietnamese name.

    ``ten_gods_by_element`` is ``{element: group}`` from the thập thần layer — the relation, which is
    a lookup, not a judgement. ``occurrence_counts`` is ``{element: n}``, carried onto each verdict
    for reference and read by exactly one thing: whether the element occurs at all, which is the
    difference between *nhược* and *khuyết*.
    """
    if len(pillars) < 2 or not ten_gods_by_element:
        return {}
    month_chi = int(pillars[1]["chiIndex"]) % 12
    month_element = CHI_ELEMENT[month_chi]
    counts = occurrence_counts or {}

    stems = _pillar_stems(pillars)
    out: dict[str, dict] = {}
    for element, group in ten_gods_by_element.items():
        state = seasonal_state(month_element, element)
        # The day stem is excluded from ``thấu can``. A thập thần is a relation *to* the day master,
        # so the day master is not a Tỷ Kiên of itself — and counting it as one made the two subjects
        # disagree in words on the same chart: the day master came out thiên nhược (its ``đắc thế``
        # gate correctly looks for support other than itself) while Tỷ Kiếp came out thiên vượng, on
        # the strength of the day stem alone. Two verdicts about the same element, in opposite
        # directions, is the traceability defect wearing a new coat.
        in_stems = [
            {"can": CAN[c], "pillar": label}
            for index, (c, label) in enumerate(stems)
            if CAN_ELEMENT[c] == element and index != 2
        ]
        roots = _roots_of(pillars, element)
        count = int(counts.get(element, 0))
        gates = [
            _gate(
                "DAC_LENH",
                state in FAVOURABLE_SEASONAL_STATES,
                f"nguyệt lệnh {CHI[month_chi]} (hành {month_element}) → {element} ở trạng thái "
                f"{SEASONAL_LABELS[state]['vi']}",
                "SEASON",
            ),
            _gate(
                "THAU_CAN",
                bool(in_stems),
                ("thấu can: " + _stems_text(in_stems)) if in_stems
                else f"{element} không có mặt trong ba thiên can còn lại (nhật can không tự là "
                     "thập thần của chính nó)",
                "STEM",
                in_stems,
            ),
            _gate(
                "THONG_CAN",
                bool(roots),
                ("thông căn: " + _roots_text(roots)) if roots
                else f"{element} không có mặt trong tàng can của bốn địa chi",
                "ROOT",
                roots,
            ),
        ]
        verdict = _verdict(
            rule_id=TEN_GOD_RULE_ID,
            subject="tenGod",
            element=element,
            state_id=state,
            gates=gates,
            occurrence_count=count,
            absent=count == 0,
        )
        verdict["tenGod"] = group
        verdict["monthBranch"] = CHI[month_chi]
        verdict["monthElement"] = month_element
        out[group] = verdict
    return out


def ruleset_dict() -> dict:
    """The ruleset's identity, as the chart carries it to the browser and the PDF."""
    return {
        "version": RULESET_VERSION,
        "status": RULESET_STATUS,
        "dayMasterRuleId": DAY_MASTER_RULE_ID,
        "tenGodRuleId": TEN_GOD_RULE_ID,
        "seasonalCells": RULESET_SOURCE["seasonalCells"],
        "grading": RULESET_SOURCE["grading"],
        "notCounted": RULESET_SOURCE["notCounted"],
        "notImplemented": RULESET_SOURCE["notImplemented"],
    }


# --- Verification ----------------------------------------------------------------------------------


def verify_tables() -> list[str]:
    """Check the locked tables against the rule, and against themselves. Returns a list of problems.

    Five ways of being wrong are excluded: a missing month element, a missing cell, an unknown state,
    a cell that disagrees with :func:`derive_seasonal_state`, and a vocabulary entry without a
    display. The grading map is checked too — a verdict id with no label would produce a ``KeyError``
    deep inside a reading rather than here.
    """
    problems: list[str] = []
    if len(SEASONAL_TABLE) != 5:
        problems.append(f"expected 5 month elements, found {len(SEASONAL_TABLE)}")
    for month_element in ELEMENTS:
        row = SEASONAL_TABLE.get(month_element)
        if row is None:
            problems.append(f"missing month element: {month_element}")
            continue
        if len(row) != 5:
            problems.append(f"{month_element}: expected 5 elements, found {len(row)}")
        for element in ELEMENTS:
            if element not in row:
                problems.append(f"{month_element}: missing element {element}")
                continue
            got = row[element]
            if got not in SEASONAL_STATE_IDS:
                problems.append(f"{month_element}/{element}: unknown state {got!r}")
                continue
            expected = derive_seasonal_state(month_element, element)
            if got != expected:
                problems.append(
                    f"{month_element}/{element}: table says {got}, rule says {expected}"
                )
    for state_id in SEASONAL_STATE_IDS:
        entry = SEASONAL_LABELS.get(state_id)
        if not entry:
            problems.append(f"no display for seasonal state {state_id}")
            continue
        for field in ("vi", "zh", "en"):
            if not entry.get(field):
                problems.append(f"{state_id}: missing display field {field}")
    for strength_id in STRENGTH_IDS:
        entry = STRENGTH_LABELS.get(strength_id)
        if not entry:
            problems.append(f"no display for verdict {strength_id}")
            continue
        for field in ("vi", "zh", "en"):
            if not entry.get(field):
                problems.append(f"{strength_id}: missing display field {field}")
        if strength_id not in STRENGTH_RANK:
            problems.append(f"{strength_id}: no rank")
    for gates, subject in ((DAY_MASTER_GATES, "day master"), (TEN_GOD_GATES, "ten god")):
        if len(gates) != 3:
            problems.append(f"{subject}: grading assumes 3 gates, found {len(gates)}")
        for gate_id in gates:
            if gate_id not in GATE_QUESTION:
                problems.append(f"{subject}: gate {gate_id} has no question")
    for n in range(4):
        if VERDICT_BY_GATES.get(n) not in STRENGTH_IDS:
            problems.append(f"no verdict for {n} gates")
    return problems


# The tables are verified at import, not in a test someone can forget to run — the same stance
# ten_gods.py takes, and for the same reason: every consumer presents these words to the reader as
# certain, so there is no degraded mode worth having.
_PROBLEMS = verify_tables()
if _PROBLEMS:  # pragma: no cover — only reachable if the locked tables are edited
    raise StrengthRuleError(
        f"STRENGTH_RULE_ERROR: {RULESET_VERSION} failed verification: " + "; ".join(_PROBLEMS)
    )
del _PROBLEMS
