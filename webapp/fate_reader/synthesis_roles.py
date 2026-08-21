"""Fate Reader — synthesis **roles**: what job each approved factor performs in a reading.

:mod:`fate_reader.product_interpretation` publishes a set of approved firings for a chart, and
:mod:`fate_reader.product_synthesis` composes them into one reading per axis and palace. The bug this
module exists to fix is that the composition ranked its inputs by *scope specificity* alone, which
cannot tell **what defines a domain** (the resident chính tinh structure of a palace) from **what
modifies how that domain expresses** (a Tràng Sinh stage, brightness, Tuần/Triệt, a Tứ Hóa). The
symptom was a career reading led by *Suy tại Quan Lộc* while the resident Tử Vi + Thiên Tướng
structure barely participated.

The correction is a **semantic role** for every input, derived from what the engine already
publishes — a firing's scope and firing kind — and never from a hand-written list of star names. A
role answers "what job does this factor perform?", not "is it good or bad". The nine roles are the
§3–§9 vocabulary of the content brief:

* ``DOMAIN_CORE`` — a resident chính tinh; it *defines* what the palace's domain is on this chart.
* ``STRUCTURAL_CORE`` — Thân cư / Mệnh–Cục; a chart-structural fact that shapes the whole reading.
* ``REINFORCER`` / ``COUNTERBALANCE`` — relational roles, assigned during synthesis when a factor
  agrees with or opposes the base tendency's dimension. Not derivable from scope alone.
* ``TRANSFORMATION_MODIFIER`` — a natal Tứ Hóa; it emphasises, it does not define.
* ``EXPRESSION_MODIFIER`` — brightness / Tuần / Triệt / vô chính diệu; *how* a tendency shows.
* ``TIMING_MODIFIER`` — a Tràng Sinh stage; the *tone of a phase*, not a tendency of its own.
* ``CONTEXT`` — a palace-domain frame or the Âm Dương profile; true of everyone, so it may frame a
  domain but may never draw its conclusion.
* ``EVIDENCE_ONLY`` — methodology; belongs to the technical evidence, never to a reading.

The one behaviour this module adds on top of classification is a **resident domain core**: for a
non-Mệnh palace that holds a chính tinh, the engine never emits a per-star firing (only Mệnh does),
so the synthesis had no ``DOMAIN_CORE`` to lead with and fell back to a modifier. :func:
`domain_core_firings` builds that missing firing from the same approved ``PR_STAR_AT_MENH_*`` content
Mệnh already uses, so nothing new is written and the freeze holds. A palace with **no** resident
chính tinh — a vô chính diệu palace such as Tật Ách — yields no core, so its existing borrowed-star
reading is left exactly as it was.
"""

from __future__ import annotations

from . import product_interpretation as pi

# --- The nine roles (§3–§9) --------------------------------------------------------------------------

DOMAIN_CORE = "DOMAIN_CORE"
STRUCTURAL_CORE = "STRUCTURAL_CORE"
REINFORCER = "REINFORCER"
COUNTERBALANCE = "COUNTERBALANCE"
TRANSFORMATION_MODIFIER = "TRANSFORMATION_MODIFIER"
EXPRESSION_MODIFIER = "EXPRESSION_MODIFIER"
TIMING_MODIFIER = "TIMING_MODIFIER"
CONTEXT = "CONTEXT"
EVIDENCE_ONLY = "EVIDENCE_ONLY"

ROLES: tuple[str, ...] = (
    DOMAIN_CORE, STRUCTURAL_CORE, REINFORCER, COUNTERBALANCE, TRANSFORMATION_MODIFIER,
    EXPRESSION_MODIFIER, TIMING_MODIFIER, CONTEXT, EVIDENCE_ONLY,
)

#: The two roles that *define* a domain and are therefore lead-eligible by default. Everything else
#: may lead only when an approved rule explicitly says it materially changes the domain — and then it
#: must carry a named justification (see :data:`LEAD_REASONS`).
CORE_ROLES: frozenset = frozenset({DOMAIN_CORE, STRUCTURAL_CORE})

#: The ``lead_role`` recorded when **both** cores are present and have been composed (see
#: :data:`LEAD_REASON_COMPOSED_CORES`). It is not a role a *firing* can carry — no single factor is
#: both an identity and an embedding — which is why it is deliberately outside :data:`CORE_ROLES`.
COMPOSED_CORE = "DOMAIN_CORE+STRUCTURAL_CORE"

#: Values of ``lead_role`` that mean "a core led this section". A section's lead role is either one
#: firing's role or, when the two cores were composed, :data:`COMPOSED_CORE` — so a membership test
#: on :data:`CORE_ROLES` alone would read a composed lead as modifier-led and demand a justification
#: it does not need.
LEAD_CORE_ROLES: frozenset = frozenset(CORE_ROLES | {COMPOSED_CORE})

#: Roles that modify *how* a tendency expresses rather than asserting one. They are demoted out of
#: the counterpart slot and attached to the thesis as a condition instead.
MODIFIER_ROLES: frozenset = frozenset({
    TRANSFORMATION_MODIFIER, EXPRESSION_MODIFIER, TIMING_MODIFIER})

#: The default order a reader should meet factors in (§10): a domain core first, then chart
#: structure, then a major transformation/interaction, then context, then expression modifiers, then
#: timing. It is a *semantic* order, not a numeric score.
LEAD_ROLE_RANK: dict[str, int] = {
    DOMAIN_CORE: 0,
    STRUCTURAL_CORE: 1,
    TRANSFORMATION_MODIFIER: 2,
    CONTEXT: 3,
    EXPRESSION_MODIFIER: 4,
    TIMING_MODIFIER: 5,
    REINFORCER: 6,
    COUNTERBALANCE: 6,
    EVIDENCE_ONLY: 9,
}

#: Scope → role, the whole of the derivation. It reads the firing's scope, which the engine already
#: assigns, and nothing else. ``REINFORCER`` / ``COUNTERBALANCE`` are absent on purpose: they are
#: relational and are assigned by the synthesis, not by a scope.
_SCOPE_ROLE: dict[str, str] = {
    pi.SCOPE_STAR_AT_MENH: DOMAIN_CORE,
    pi.SCOPE_THAN_CU: STRUCTURAL_CORE,
    pi.SCOPE_MENH_CUC: STRUCTURAL_CORE,
    pi.SCOPE_TU_HOA: TRANSFORMATION_MODIFIER,
    pi.SCOPE_BRIGHTNESS: EXPRESSION_MODIFIER,
    pi.SCOPE_TUAN_TRIET: EXPRESSION_MODIFIER,
    pi.SCOPE_VO_CHINH_DIEU: EXPRESSION_MODIFIER,
    pi.SCOPE_TRANG_SINH: TIMING_MODIFIER,
    pi.SCOPE_PALACE_DOMAIN: CONTEXT,
    pi.SCOPE_YIN_YANG: CONTEXT,
}

#: Named justifications a section can carry for its lead. §10/§38 require any modifier-led section to
#: say *why* it is led by a modifier rather than by a core; a core-led section records the ordinary
#: reason for completeness.
LEAD_REASON_RESIDENT_CORE = "resident chính tinh defines the domain"
LEAD_REASON_VCD = "vô chính diệu — no resident chính tinh; read through borrowed stars and modifiers"
LEAD_REASON_NO_CORE = "no resident chính tinh available; led by the most specific factor present"
#: Both cores are present, so neither is the lead — they are composed. The domain core says what the
#: domain's mechanism *is*; the structural core says how deeply that domain is embedded in the life.
LEAD_REASON_COMPOSED_CORES = (
    "domain core defines the mechanism; structural core sets how central it is in the life")

LEAD_REASONS: tuple[str, ...] = (
    LEAD_REASON_RESIDENT_CORE, LEAD_REASON_VCD, LEAD_REASON_NO_CORE, LEAD_REASON_COMPOSED_CORES)


# --- Classification ----------------------------------------------------------------------------------


def role_for(firing: pi.Firing) -> str:
    """The semantic role this firing performs, from its scope. Methodology is ``EVIDENCE_ONLY``."""
    scope = getattr(firing, "scope", "")
    if scope == pi.SCOPE_PALACE_DOMAIN:
        return CONTEXT
    role = _SCOPE_ROLE.get(scope, CONTEXT)
    # A substantive rule whose own summary is methodology is evidence, not a reading. Rare, but the
    # role has to be honest about it or the audit would count it as a lead-eligible factor.
    if role in CORE_ROLES:
        try:
            summary = firing.rule.user_summary_vi
        except Exception:  # noqa: BLE001 - a missing rule is simply not evidence we can read
            summary = ""
        if summary and _is_methodology(summary):
            return EVIDENCE_ONLY
    return role


def _is_methodology(text: str) -> bool:
    # Imported lazily to avoid a synthesis ↔ roles import cycle at module load.
    from . import product_synthesis as ps  # noqa: PLC0415
    return ps.is_methodology(text)


def is_core(firing: pi.Firing) -> bool:
    """True when this firing defines a domain (resident chính tinh) or the chart's structure."""
    return role_for(firing) in CORE_ROLES


def is_domain_core(firing: pi.Firing) -> bool:
    """True when this firing is the domain's own identity — what its mechanism fundamentally is."""
    return role_for(firing) == DOMAIN_CORE


def is_structural_core(firing: pi.Firing) -> bool:
    """True when this firing is a chart-structural fact about how the domain sits in the life.

    Thân cư and Mệnh–Cục answer a *different* question from a resident chính tinh: not "what is this
    domain like?" but "how strongly, and in what way, is it embedded in the person's overall life
    structure?". Neither outranks the other — see :data:`LEAD_REASON_COMPOSED_CORES`.
    """
    return role_for(firing) == STRUCTURAL_CORE


def is_core_lead(lead_role: str) -> bool:
    """True when a section's recorded ``lead_role`` means a core led it, composed or not."""
    return lead_role in LEAD_CORE_ROLES


def is_timing_or_transformation(firing: pi.Firing) -> bool:
    """True for a Tràng Sinh stage or a Tứ Hóa — a factor that tones or emphasises, never defines."""
    return role_for(firing) in (TIMING_MODIFIER, TRANSFORMATION_MODIFIER)


def lead_rank(firing: pi.Firing) -> int:
    """This firing's place in the §10 default lead order, most domain-defining first."""
    return LEAD_ROLE_RANK.get(role_for(firing), LEAD_ROLE_RANK[CONTEXT])


# --- The resident domain core ------------------------------------------------------------------------


def _palace(chart: dict, palace_name: str) -> dict | None:
    for p in chart.get("palaces") or []:
        if str(p.get("name") or "") == palace_name:
            return p
    return None


def is_vcd(chart: dict, palace_name: str) -> bool:
    """True when ``palace_name`` is vô chính diệu on this chart (no resident main star)."""
    palace = _palace(chart, palace_name)
    return bool(palace is not None and palace.get("voChinhDieu"))


def resident_chinh_tinh(chart: dict, palace_name: str) -> list[dict]:
    """The chính tinh actually resident at ``palace_name`` on this chart, or ``[]``.

    Returns ``[]`` for a vô chính diệu palace on purpose: a palace with no resident main star has no
    domain core, and forcing one is exactly the VCD regression §19 forbids.
    """
    palace = _palace(chart, palace_name)
    if palace is None or palace.get("voChinhDieu"):
        return []
    return [s for s in (palace.get("stars") or []) if s.get("kind") == "chính"]


def domain_core_firings(chart: dict, palace_name: str) -> list[pi.Firing]:
    """The ``DOMAIN_CORE`` firings for a **non-Mệnh** palace's resident chính tinh.

    The engine only emits a per-star firing for Mệnh (``evaluate`` rule 9), so every other palace's
    resident structure is invisible to the synthesis. This rebuilds that firing from the *same*
    approved ``PR_STAR_AT_MENH_*`` rule Mệnh already reads — same text, same dimensions, same fact
    ids for provenance — so nothing new is written and the semantic freeze holds. It is used only
    inside :mod:`fate_reader.product_synthesis`; it never enters :func:`product_interpretation.
    evaluate`, so the canonical activation record, ``semanticSnapshotId`` and ``provenanceHash`` are
    untouched.

    Returns ``[]`` for Mệnh (already fired), for a vô chính diệu palace, or for a palace with no
    publishable resident chính tinh.
    """
    if palace_name == "Mệnh":
        return []
    palace = _palace(chart, palace_name)
    if palace is None:
        return []
    branch = int(palace.get("branch", -1))
    out: list[pi.Firing] = []
    for star in resident_chinh_tinh(chart, palace_name):
        star_vi = str(star.get("name") or "")
        if star_vi not in pi.CHINH_TINH:
            continue
        code = pi.canon.ALL_STAR_CODES.get(star_vi, "") or star_vi
        rid = f"PR_STAR_AT_MENH_{code}_v1"
        if not pi.publishable(rid)[0]:
            continue
        star_fact = pi._star_fact_id(chart, star_vi, branch)   # noqa: SLF001 - module-level helper
        if not star_fact:
            continue
        palace_fact = pi._palace_fact_id(chart, palace_name)   # noqa: SLF001 - module-level helper
        fact_ids = tuple(dict.fromkeys(f for f in (star_fact, palace_fact) if f))
        out.append(pi.Firing(
            rule_id=rid, scope=pi.SCOPE_STAR_AT_MENH, subject_vi=star_vi, palace=palace_name,
            fact_ids=fact_ids, topic_ids=pi.RULES[rid].topic_ids))
    return out


def categorize(firings) -> dict:
    """Group ``firings`` by their §36 audit bucket, keyed by role name.

    Reinforcer/counterbalance are relational roles the synthesis assigns against the base tendency,
    so a raw firing never classifies as one here — those buckets come from the synthesized
    interpretation's ``reinforcing`` / ``counterbalancing`` subjects instead. Everything else (the
    two cores, the three modifier kinds, context, evidence) is derivable from scope alone.
    """
    buckets: dict[str, list] = {role: [] for role in ROLES}
    for firing in firings:
        buckets[role_for(firing)].append(firing)
    return buckets


def base_structure(chart: dict, palace_name: str) -> str:
    """A factual label naming the resident structure and its brightness, for the audit only.

    This is **not** user-facing prose — it names stars, which a reading never does — it is the
    "what is actually here" line §11/§36 ask a synthesis to record so its choice of thesis can be
    checked against the structure rather than trusted.
    """
    parts: list[str] = []
    for star in resident_chinh_tinh(chart, palace_name):
        name = str(star.get("name") or "")
        bright = str(star.get("bright") or "").strip()
        parts.append(f"{name} ({bright})" if bright else name)
    if not parts:
        return ""
    return " + ".join(parts) + f" tại {palace_name}"


def structural_embedding(firings) -> str:
    """A factual label naming the ``STRUCTURAL_CORE`` facts among ``firings``, for the audit only.

    The counterpart to :func:`base_structure`. It is read off the firings the engine already
    published — never a hand-written list — so a new structural rule is picked up with no edit here.
    """
    subjects: list[str] = []
    for firing in firings:
        if role_for(firing) != STRUCTURAL_CORE:
            continue
        subject = str(getattr(firing, "subject_vi", "") or "")
        if subject and subject not in subjects:
            subjects.append(subject)
    return " + ".join(subjects)
