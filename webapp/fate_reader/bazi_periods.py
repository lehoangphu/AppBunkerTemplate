"""Fate Reader — Bát Tự **luck pillar and annual** interpretation (§26–§28).

The gap this closes
===================

:mod:`fate_reader.bazi_interpretation` and :mod:`fate_reader.bazi_synthesis` gave Bát Tự a real
product reading of the **natal** chart. Neither says anything about *time*: §26 asks for an
independent reading of the current Bát Tự luck pillar and §27 for the viewing year read inside it,
and the shipped reading has no luck-pillar or annual path at all. That is the whole of this module.

Two spans, one shape
====================

§26 asks four questions of the luck pillar — what stems and branches it introduces, which ten gods
it emphasises, what it does to the natal structure, which natal themes come forward — and §27 asks
the same four of the year. They are the same question at two spans, so one code path answers both
over :class:`PeriodState`. A separate annual path would be a second place for the same doctrine to
drift, and drift between a decade reading and a year reading is invisible until someone reads both.

The invariant that outranks everything here
===========================================

**§28: the Bát Tự clock is Bát Tự's own.** A Bát Tự luck pillar starts at the age the solar-term
distance gives it — 30.37 for the reference fixture, not a round number and not a Tử Vi đại vận
boundary. The engine already keeps the two runs apart by not nesting ``baziLuck`` under ``daiVan``;
this module keeps them apart by never importing :mod:`fate_reader.decade` and never reading a Tử Vi
period. Nothing here may be "aligned" to the other system, in either direction.

What a period may and may not say
=================================

A period **emphasises**; it does not **cause**. That is the only claim the technical state supports:
the pillar introduces a stem and a branch, those map to ten-god groups through the locked
``BAZI_TEN_GODS_CANONICAL_v1.0`` table, and a group that arrives is a group that gets more airtime.
No event is predicted, and :data:`PERIOD_LIMIT` says so on every emitted reading rather than once in
a footnote nobody reads.

What makes it *this* chart's period
===================================

:func:`_natal_note`. The same Mậu Thân pillar emphasises Tài for everybody alive; what differs is
whether Tài was already carrying the chart, already thin, or absent from it. Without that sentence a
period reading is a property of the calendar, which is exactly the generic output §33 forbids.
"""

from __future__ import annotations

from dataclasses import dataclass

from . import bazi_states as bst
from . import product_interpretation as pi
from . import strength as st
from . import ten_gods

AUTHORITY = pi.AUTHORITY_PRODUCT_SYNTHESIS

PERIOD_POLICY_ID = "FR_BAZI_PERIOD_INTERPRETATION_POLICY"
PERIOD_POLICY_VERSION = "1.0"
PERIOD_POLICY_REF = f"{PERIOD_POLICY_ID}_v{PERIOD_POLICY_VERSION}"

KIND_LUCK_PILLAR = "LUCK_PILLAR"
KIND_YEAR = "YEAR"

PERIOD_LIMIT = ("Giai đoạn chỉ làm nổi lên phần đã có sẵn trong lá số gốc, không tạo ra sự việc và "
                "không định trước bất kỳ sự việc nào.",)

YEAR_LIMIT = ("Năm được đọc trong bối cảnh đại vận Bát Tự đang chạy; nó nhấn thêm vào một chiều của "
              "cấu trúc, không kết luận sự việc.",)

#: What a group being brought forward by a period means, as opportunity **and** as pressure. Both
#: halves are required: a period reading that listed only opportunities would be a forecast with the
#: risk column deleted, which is the shape this genre fails in most often.
PERIOD_GROUP_CONTENT: dict[str, dict] = {
    "PEERS": {
        "theme": "phần tự đứng và quan hệ ngang hàng được nhấn lên",
        "opportunity": ("Giai đoạn này thuận cho việc tự quyết, tự làm và đứng ngang hàng với "
                        "người khác."),
        "pressure": ("Cũng là quãng dễ có chuyện chia phần trong việc chung, nên ranh giới cần rõ "
                     "hơn bình thường."),
        "practical": "Viết rõ phần của mỗi bên trước khi bắt đầu việc làm chung.",
        "dimensions": (pi.DIM_SELF_DIRECTION, pi.DIM_INITIATIVE),
    },
    "OUTPUT": {
        "theme": "phần làm ra và nói ra được nhấn lên",
        "opportunity": ("Giai đoạn này thuận cho việc tạo ra cái của mình và đưa nó ra ngoài; phần "
                        "thể hiện có chỗ để đi."),
        "pressure": "Đi kèm là xu hướng nói nhanh hơn cân nhắc, nhất là khi gặp khuôn khổ.",
        "practical": "Chọn một việc để đưa ra cho xong, thay vì mở thêm nhiều hướng mới.",
        "dimensions": (pi.DIM_EXPRESSION_MODE, pi.DIM_CHANGE),
    },
    "WEALTH": {
        "theme": "phần nguồn lực và việc thực tế được nhấn lên",
        "opportunity": ("Giai đoạn này đưa chú ý về nguồn lực: cách kiếm, cách quản, và những việc "
                        "có kết quả đo được."),
        "pressure": "Phần phải xử lý thực tế nhiều lên, nên thời gian cho việc dài dễ bị lấn.",
        "practical": "Đặt trước nguyên tắc giữ, trước khi dòng vào tăng lên.",
        "dimensions": (pi.DIM_RESOURCE, pi.DIM_WORKING_STYLE),
    },
    "OFFICER": {
        "theme": "phần trách nhiệm và khuôn khổ được nhấn lên",
        "opportunity": ("Giai đoạn này hay đi kèm vai trò hoặc phần việc được giao rõ hơn trước."),
        "pressure": "Áp lực và chuẩn phải giữ cũng tăng theo, và thường tăng trước phần quyền.",
        "practical": "Khi nhận thêm trách nhiệm, nói rõ phần quyền và phần thời gian đi kèm.",
        "dimensions": (pi.DIM_WORKING_STYLE, pi.DIM_FRICTION),
    },
    "RESOURCE": {
        "theme": "phần học hỏi và chỗ dựa được nhấn lên",
        "opportunity": ("Giai đoạn này thuận cho việc bổ nền: học, tích luỹ, và tìm lại chỗ dựa "
                        "phía sau."),
        "pressure": "Dễ ở lại trong phần chuẩn bị lâu hơn cần, nên bước bắt tay làm bị lùi.",
        "practical": "Đặt hạn cho giai đoạn chuẩn bị và một mốc để bắt đầu.",
        "dimensions": (pi.DIM_KNOWLEDGE, pi.DIM_STABILITY),
    },
}


@dataclass(frozen=True)
class PeriodState:
    """What a Bát Tự period *introduces*, as canonical fact rather than as meaning."""

    kind: str
    label: str
    can: str
    chi: str
    name: str
    start_year: int
    end_year: int
    stem_group_id: str
    stem_god_vi: str
    branch_element: str
    hidden_group_ids: tuple[str, ...]
    emphasises: tuple[str, ...]
    supports_day_master: bool
    index: int = 0
    start_age: float = 0.0
    end_age: float = 0.0

    def to_dict(self) -> dict:
        return {
            "kind": self.kind, "label": self.label, "can": self.can, "chi": self.chi,
            "name": self.name, "index": self.index, "startYear": self.start_year,
            "endYear": self.end_year, "startAge": self.start_age, "endAge": self.end_age,
            "stemGroupId": self.stem_group_id,
            "stemGroupVi": bst.GROUP_VI_BY_ID.get(self.stem_group_id, ""),
            "stemGodVi": self.stem_god_vi, "branchElement": self.branch_element,
            "hiddenGroupIds": list(self.hidden_group_ids),
            "emphasises": list(self.emphasises),
            "emphasisesVi": [bst.GROUP_VI_BY_ID.get(g, "") for g in self.emphasises],
            "supportsDayMaster": self.supports_day_master,
        }


@dataclass(frozen=True)
class BaziPeriodInterpretation:
    """One Bát Tự period read against the natal structure. No field can hold a prediction."""

    kind: str
    label: str
    name: str
    start_year: int
    end_year: int
    primary_theme: str
    thesis: str
    explanation: tuple[str, ...]
    opportunities: tuple[str, ...]
    pressures: tuple[str, ...]
    practical_expression: tuple[str, ...]
    summary: str
    limitations: tuple[str, ...]
    dimensions: tuple[str, ...]
    emphasised_groups: tuple[str, ...]
    technical: tuple[str, ...] = ()
    authority: str = AUTHORITY
    policy_ref: str = PERIOD_POLICY_REF

    @property
    def is_empty(self) -> bool:
        return not self.emphasised_groups

    def to_dict(self) -> dict:
        return {
            "kind": self.kind, "label": self.label, "name": self.name,
            "startYear": self.start_year, "endYear": self.end_year,
            "primaryTheme": self.primary_theme, "thesis": self.thesis,
            "explanation": list(self.explanation), "opportunities": list(self.opportunities),
            "pressures": list(self.pressures),
            "practicalExpression": list(self.practical_expression),
            "summary": self.summary, "limitations": list(self.limitations),
            "dimensions": list(self.dimensions),
            "emphasisedGroups": list(self.emphasised_groups),
            "emphasisedGroupsVi": [bst.GROUP_VI_BY_ID.get(g, "") for g in self.emphasised_groups],
            "technical": list(self.technical),
            "authority": self.authority, "policyRef": self.policy_ref,
        }


def _day_stem(chart: dict) -> str:
    for pillar in (chart or {}).get("pillars") or ():
        if (pillar or {}).get("label") in ("Ngày", "Day"):
            return str(pillar.get("can") or "")
    return ""


def current_luck_pillar(chart: dict) -> dict | None:
    """The Bát Tự luck pillar covering the viewing year — Bát Tự's own run, never Tử Vi's (§28)."""
    luck = (chart or {}).get("baziLuck") or {}
    view = int(((chart or {}).get("viewYear") or {}).get("year") or 0)
    latest_started = None
    for pillar in luck.get("pillars") or ():
        start = int(pillar.get("startYear") or 0)
        end = int(pillar.get("endYear") or 0)
        if start <= view < end:
            return pillar
        if start <= view:
            latest_started = pillar
    return latest_started


def _period_state(*, kind: str, label: str, can: str, chi: str, day_can: str, start_year: int,
                  end_year: int, index: int = 0, start_age: float = 0.0,
                  end_age: float = 0.0) -> PeriodState | None:
    if not (can and chi and day_can):
        return None
    stem_fact = ten_gods.fact(day_can, can)
    stem_group = str(stem_fact.get("tenGodGroup") or "")
    chi_index = st.CHI.index(chi) if chi in st.CHI else -1
    branch_element = st.CHI_ELEMENT[chi_index] if chi_index >= 0 else ""
    hidden: list[str] = []
    if chi_index >= 0:
        for stem_index in st.TANG_CAN.get(chi_index, ()):
            gid = str((ten_gods.fact(day_can, ten_gods.STEMS[stem_index]) or {})
                      .get("tenGodGroup") or "")
            if gid and gid not in hidden:
                hidden.append(gid)
    emphasises: list[str] = []
    for gid in [stem_group] + hidden:
        if gid and gid not in emphasises:
            emphasises.append(gid)
    return PeriodState(
        kind=kind, label=label, can=can, chi=chi, name=f"{can} {chi}",
        start_year=start_year, end_year=end_year, index=index,
        start_age=start_age, end_age=end_age, stem_group_id=stem_group,
        stem_god_vi=str(stem_fact.get("tenGodVi") or ""), branch_element=branch_element,
        hidden_group_ids=tuple(hidden), emphasises=tuple(emphasises),
        supports_day_master=any(gid in ("PEERS", "RESOURCE") for gid in emphasises))


def luck_pillar_state(chart: dict) -> PeriodState | None:
    pillar = current_luck_pillar(chart)
    if not pillar:
        return None
    return _period_state(
        kind=KIND_LUCK_PILLAR, label="Đại vận Bát Tự", can=str(pillar.get("can") or ""),
        chi=str(pillar.get("chi") or ""), day_can=_day_stem(chart),
        start_year=int(pillar.get("startYear") or 0), end_year=int(pillar.get("endYear") or 0),
        index=int(pillar.get("index") or 0), start_age=float(pillar.get("startAge") or 0.0),
        end_age=float(pillar.get("endAge") or 0.0))


def year_state(chart: dict) -> PeriodState | None:
    view = (chart or {}).get("viewYear") or {}
    parts = str(view.get("yearName") or "").split()
    if len(parts) != 2:
        return None
    year = int(view.get("year") or 0)
    return _period_state(kind=KIND_YEAR, label="Năm", can=parts[0], chi=parts[1],
                         day_can=_day_stem(chart), start_year=year, end_year=year)


def _natal_note(group_states: dict, group_id: str) -> str:
    """What this chart's natal structure already says about the group the period brings forward."""
    state = (group_states or {}).get(group_id) or {}
    name = bst.GROUP_VI_BY_ID.get(group_id, group_id)
    prominence = str(state.get("prominence") or "")
    if prominence == "PROMINENT":
        return (f"Trong lá số gốc, nhóm {name} vốn đã nổi rõ, nên giai đoạn này làm đậm thêm một "
                f"chiều vốn đã mạnh chứ không mở ra chiều mới.")
    if prominence == "ABSENT_OR_MINIMAL":
        return (f"Trong lá số gốc, nhóm {name} gần như không có, nên giai đoạn này đưa vào một "
                f"chiều mà cấu trúc gốc ít quen dùng — phần mới mẻ và phần lạ lẫm đi cùng nhau.")
    if prominence:
        return (f"Trong lá số gốc, nhóm {name} ở mức {state.get('prominenceVi', '')}, nên giai "
                f"đoạn này là quãng chiều đó được dùng tới nhiều hơn bình thường.")
    return ""


def interpret(state: PeriodState | None, group_states: dict, *,
              is_year: bool = False) -> BaziPeriodInterpretation | None:
    """One period's reading. ``None`` when the chart has no such period to read."""
    if state is None:
        return None
    groups = [gid for gid in state.emphasises if gid in PERIOD_GROUP_CONTENT][:2]
    if not groups:
        return None
    lead = PERIOD_GROUP_CONTENT[groups[0]]

    explanation = [(f"{state.label} {state.name} đưa vào can {state.can} — {state.stem_god_vi} của "
                    f"nhật chủ — và chi {state.chi} thuộc hành {state.branch_element}, nên "
                    f"{lead['theme']}.")]
    note = _natal_note(group_states, groups[0])
    if note:
        explanation.append(note)

    dimensions: list[str] = []
    opportunities: list[str] = []
    pressures: list[str] = []
    practical: list[str] = []
    for gid in groups:
        content = PERIOD_GROUP_CONTENT[gid]
        opportunities.append(content["opportunity"])
        pressures.append(content["pressure"])
        practical.append(content["practical"])
        for dim in content["dimensions"]:
            if dim not in dimensions:
                dimensions.append(dim)

    pressures.append(
        "Giai đoạn có phần nâng nhật chủ, nên sức tự mang trong quãng này khá hơn mức nền."
        if state.supports_day_master else
        "Giai đoạn không có phần nâng nhật chủ, nên phần dùng sức cần được chia đều hơn.")

    technical = [
        f"Can {state.can}: {state.stem_god_vi} "
        f"({bst.GROUP_VI_BY_ID.get(state.stem_group_id, '')}).",
        f"Chi {state.chi}: hành {state.branch_element}.",
        "Tàng can trong chi thuộc các nhóm: "
        + ", ".join(bst.GROUP_VI_BY_ID.get(g, g) for g in state.hidden_group_ids) + ".",
    ]
    if state.end_year > state.start_year:
        technical.append(
            f"Khoảng: {state.start_year}–{state.end_year}, tuổi {state.start_age:.2f}–"
            f"{state.end_age:.2f} theo mốc khởi vận riêng của hệ Bát Tự.")

    summary = f"{state.name}: {lead['theme']}."
    return BaziPeriodInterpretation(
        kind=state.kind, label=state.label, name=state.name, start_year=state.start_year,
        end_year=state.end_year, primary_theme=lead["theme"], thesis=summary,
        explanation=tuple(explanation), opportunities=tuple(opportunities),
        pressures=tuple(pressures), practical_expression=tuple(practical), summary=summary,
        limitations=(YEAR_LIMIT if is_year else PERIOD_LIMIT), dimensions=tuple(dimensions),
        emphasised_groups=tuple(groups), technical=tuple(technical))


def periods(chart: dict) -> dict:
    """Both Bát Tự periods for one chart, in one pass over the group states."""
    group_states = bst.ten_god_group_states(chart)
    return {
        "period": interpret(luck_pillar_state(chart), group_states),
        "year": interpret(year_state(chart), group_states, is_year=True),
    }


def summary() -> dict:
    return {
        "policyRef": PERIOD_POLICY_REF,
        "groups": list(PERIOD_GROUP_CONTENT),
        "clock": "bazi_luck_pillar",
        "independentOfTuVi": True,
    }
