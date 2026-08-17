"""Source Locking S2.7 §2–4 — a cung's main-star state, said outright instead of inferred.

Before this module, "cung X vô chính diệu" was true in the engine but **traceable only sideways**.
The state lived as a boolean on the chart, and the only fact ids a claim could point at were the
*borrowed* stars — which come from the facing cung. So the audit trail for a statement about palace
X ran through palace X's 對宮, and the three things below were not distinguishable from one another:

======================================  ==========================================================
"checked, and this cung has a chính     nothing recorded at all
tinh"
"checked, and this cung has none"       a ``voChinhDieu`` flag plus a loan from somewhere else
"not checked"                           nothing recorded at all
======================================  ==========================================================

The first and the third being the same shape is the defect. :class:`PalaceMainStarStateFact` closes
it by recording the state of **all twelve** cung, every time, so an absence is a measurement rather
than a silence.

Three rules make it a *fact* rather than a second opinion:

* **Only resident chính tinh count.** The star fact ids come from Phase 2's ``self_palace`` facet,
  which is the same partition ``palace_context`` already publishes — there is no second resolver and
  no second definition of "chính tinh".
* **Borrowed stars never decide the state.** A vô chính diệu cung reads its facing cell's chính tinh
  as a *reading procedure*; that loan is recorded on the ``borrowed_stars`` facet and is deliberately
  absent from this record's inputs. Letting it in would make every VCD cung report ``HAS_MAIN_STAR``.
* **The facing cung is never primary evidence.** ``PALACE_VO_CHINH_DIEU`` may now point straight at
  ``state=VO_CHINH_DIEU``; it no longer has to prove itself with somebody else's stars.

The state is exactly ``HAS_MAIN_STAR`` XOR ``VO_CHINH_DIEU``, one per natal cung, twelve per chart —
see :func:`natal_main_star_states`, which refuses to return anything else.
"""

from __future__ import annotations

from dataclasses import dataclass

from . import canon, palace_context as pc, sources

#: The derivation this layer publishes. It is a *counting* rule, not a doctrinal one: "how many chính
#: tinh sit in this cung" needs no school, which is precisely why the state can be a fact while the
#: reading of it stays doctrine.
RULE_MAIN_STAR_STATE = "RULE_PALACE_MAIN_STAR_STATE_v1"

STATE_HAS_MAIN_STAR = "HAS_MAIN_STAR"
STATE_VO_CHINH_DIEU = "VO_CHINH_DIEU"
STATES = (STATE_HAS_MAIN_STAR, STATE_VO_CHINH_DIEU)


class PalaceStateError(ValueError):
    """A main-star state that does not hold together. Raised, never downgraded to a missing fact."""


@dataclass(frozen=True)
class PalaceMainStarStateFact:
    """Whether one cung has a chính tinh tọa thủ, and which ones — for every cung, always.

    ``resident_main_star_fact_ids`` is the whole evidence base. It is empty exactly when ``state`` is
    ``VO_CHINH_DIEU``, and the class enforces that both ways round, so the record cannot drift into
    claiming a state its own inputs contradict.
    """

    fact_id: str
    snapshot_id: str
    palace_ref: pc.PalaceRef
    layer_signature: str
    resident_main_star_fact_ids: tuple[str, ...]
    main_star_count: int
    state: str
    derivation_rule_id: str = RULE_MAIN_STAR_STATE
    source_ids: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if self.state not in STATES:
            raise PalaceStateError(f"{self.fact_id}: trạng thái không hợp lệ {self.state!r}")
        if self.main_star_count != len(self.resident_main_star_fact_ids):
            raise PalaceStateError(
                f"{self.fact_id}: main_star_count={self.main_star_count} nhưng có "
                f"{len(self.resident_main_star_fact_ids)} dữ kiện chính tinh"
            )
        if (self.main_star_count == 0) != (self.state == STATE_VO_CHINH_DIEU):
            raise PalaceStateError(
                f"{self.fact_id}: main_star_count={self.main_star_count} không khớp trạng thái "
                f"{self.state} — HAS_MAIN_STAR XOR VO_CHINH_DIEU là bất biến của lớp này"
            )
        if len(set(self.resident_main_star_fact_ids)) != len(self.resident_main_star_fact_ids):
            raise PalaceStateError(f"{self.fact_id}: dữ kiện chính tinh trùng nhau")

    @property
    def vo_chinh_dieu(self) -> bool:
        return self.state == STATE_VO_CHINH_DIEU

    def to_dict(self) -> dict:
        return {
            "factId": self.fact_id,
            "snapshotId": self.snapshot_id,
            "palaceRef": self.palace_ref.to_dict(),
            "layerSignature": self.layer_signature,
            "residentMainStarFactIds": list(self.resident_main_star_fact_ids),
            "mainStarCount": self.main_star_count,
            "state": self.state,
            "derivationRuleId": self.derivation_rule_id,
            "sourceIds": list(self.source_ids),
        }


def _state_source_ids(index: dict, fact_ids: tuple[str, ...]) -> tuple[str, ...]:
    """The scoped placement sources of the chính tinh this state was counted from.

    A cung **with** main stars cites the records that place them. A cung **without** cites the chính
    tinh placement chain — Cục → Tử Vi → the two series — because that is what an emptiness is
    evidence of: the whole ring was placed and none of it landed here. Neither cites
    ``FR_AN_SAO_CLASSICAL_v1.0``; §9 forbids the umbrella wherever a scoped record exists, and for
    chính tinh one always does.
    """
    out: list[str] = []

    def add(value: str) -> None:
        if value and value not in out:
            out.append(value)

    for fact_id in fact_ids:
        fact = index.get(fact_id) or {}
        add(sources.source_for_star(str((fact.get("detail") or {}).get("star") or "")))
    if not fact_ids:
        for chain in ("FR_AN_CUC_NAP_AM_v1.0", "FR_AN_TU_VI_ANCHOR_v1.0",
                      "FR_AN_TU_VI_SERIES_v1.0", "FR_AN_THIEN_PHU_SERIES_v1.0"):
            add(chain)
    return tuple(out)


def natal_main_star_states(context_set: pc.NatalPalaceContextSet, index: dict | None = None
                           ) -> tuple[PalaceMainStarStateFact, ...]:
    """Exactly twelve state facts for one natal board, one per cung, in branch order.

    ``index`` is the canonical fact index and is used only to resolve each chính tinh's **scoped**
    placement source. It is optional because the state itself does not depend on it: the state is
    counted from the context's own resident partition, so a caller without an index still gets the
    fact, only with a coarser provenance.
    """
    index = index or {}
    facts: list[PalaceMainStarStateFact] = []
    seen: set[int] = set()
    for context in sorted(context_set.contexts_by_palace_id.values(),
                          key=lambda c: int(c.palace_ref.branch_id)):
        branch = int(context.palace_ref.branch_id)
        if branch in seen:
            raise PalaceStateError(f"chi {branch} có hai cung nguyên cục")
        seen.add(branch)
        resident = tuple(
            str(fact_id) for fact_id in
            (context.self_palace.detail.get("chinhTinhFactIds") or ())
        )
        count = len(resident)
        facts.append(PalaceMainStarStateFact(
            fact_id=(
                f"palace_main_star_state:{context_set.snapshot_id}:"
                f"{context_set.layer_signature}:{context.palace_ref.branch_code}"
            ),
            snapshot_id=context_set.snapshot_id,
            palace_ref=context.palace_ref,
            layer_signature=context_set.layer_signature,
            resident_main_star_fact_ids=resident,
            main_star_count=count,
            state=STATE_VO_CHINH_DIEU if count == 0 else STATE_HAS_MAIN_STAR,
            source_ids=_state_source_ids(index, resident),
        ))
    if len(facts) != 12:
        raise PalaceStateError(f"phải có đúng 12 dữ kiện trạng thái chính tinh, đang có {len(facts)}")
    return tuple(facts)


def by_branch(facts) -> dict[int, PalaceMainStarStateFact]:
    """The twelve states keyed by branch, refusing a duplicate rather than letting one win."""
    out: dict[int, PalaceMainStarStateFact] = {}
    for fact in facts:
        branch = int(fact.palace_ref.branch_id)
        if branch in out:
            raise PalaceStateError(f"chi {branch} có hai dữ kiện trạng thái chính tinh")
        out[branch] = fact
    return out


def audit(facts) -> dict:
    """What the S2.7 acceptance report is built from — counts, never a verdict on the astrology."""
    states = tuple(facts)
    return {
        "derivationRuleId": RULE_MAIN_STAR_STATE,
        "count": len(states),
        "byState": {
            state: sorted(int(f.palace_ref.branch_id) for f in states if f.state == state)
            for state in STATES
        },
        "voChinhDieuBranches": sorted(int(f.palace_ref.branch_id) for f in states
                                      if f.vo_chinh_dieu),
        "mainStarCounts": {int(f.palace_ref.branch_id): f.main_star_count for f in states},
        "usesBorrowedStars": False,
        "usesOppositePalace": False,
        "sourceIds": sorted({sid for f in states for sid in f.source_ids}),
        "legacyUmbrellaSourceIds": sorted(
            {sid for f in states for sid in f.source_ids if sid == canon.FACT_SOURCES[
                canon.FAMILY_STAR_POSITION]}
        ),
    }
