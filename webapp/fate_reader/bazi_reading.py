"""Fate Reader — the Bát Tự **card reading** in the user reading feed (§23, §24, §25).

The gap this closes
===================

:mod:`fate_reader.bazi_synthesis` builds a genuine Bát Tự reading and ``POST /api/bazi-reading``
serves it. **Nothing calls that route.** A reader who opens their reading still meets the old door —
*"Hệ Bát Tự được xem song song với Tử Vi"* — and the reading that was built for them is reachable
only by someone holding a HTTP client. An interpretation nobody can navigate to is, from the reader's
side, indistinguishable from one that was never written.

So this module is a **projection, not a second interpretation**. It takes what
:mod:`fate_reader.bazi_synthesis` already decided and what :mod:`fate_reader.bazi_periods` adds for
time, and lays it out as cards in the feed a reader already knows how to use.

Two rules, and the second is the one that is easy to break
==========================================================

* **It selects; it never writes.** Every string leaving here came from the synthesis or the period
  reading unchanged. There is no summariser and no rewording — a card that paraphrased its own
  source would be a second interpretation layer hiding inside a presentation layer, which is exactly
  what :mod:`fate_reader.cards` exists to prevent on the Tử Vi side.
* **It uses the existing paradigm** (§24 — *do not invent a second UX paradigm*). The faces are built
  by :func:`fate_reader.cards.collapse` and :func:`fate_reader.cards.deep`, the very functions the
  Tử Vi topic cards use, and the cards join ``reading.sections`` as one more section. The client
  needed no change for that: ``renderFeedSection`` looks every card up by id and ``renderNav``
  builds its links from the sections, so **a new section is data**.

§5 governs the first card, line by line
=======================================

The overview may not lead with ``Đắc lệnh ×  Thấu can ✓  Thông căn ✓  score = 4``. It leads with the
day master and the strength verdict *in words* in its eyebrow, then a headline about the person.
The gates are level 3 — and level 3 is fetched, not shipped, for the reason the Tử Vi cards are:
a panel that is merely *hidden* still costs first paint and still has to be scrolled past in a screen
reader. :mod:`fate_reader.user_reading` moves each card's basis into the evidence store and leaves a
stub behind.
"""

from __future__ import annotations

from . import bazi_interactions as bix
from . import bazi_periods as bpd
from . import bazi_states as bst
from . import bazi_synthesis as bsy
from . import cards
from . import product_interpretation as pi
from . import strength as st
from . import user_copy

CARD_OVERVIEW = "bazi-overview"
CARD_PERIOD = "bazi-period"
CARD_YEAR = "bazi-year"

#: Topic id → card id and title. Ordered as §23 lists them, and limited to the topics the shipped
#: synthesis actually produces — a card for a topic with nothing behind it would be padding, and a
#: paragraph of general advice is worse than a missing card because a reader cannot tell them apart.
TOPIC_CARDS: tuple[tuple[str, str, str, str], ...] = (
    (pi.TOPIC_PERSONALITY, "bazi-personality", "Tính cách", "Cách nghĩ và cách làm"),
    (pi.TOPIC_CAREER, "bazi-career", "Sự nghiệp", "Cách làm việc và môi trường hợp"),
    (pi.TOPIC_FINANCE, "bazi-finance", "Tài chính", "Quan hệ với nguồn lực"),
    (pi.TOPIC_RELATIONSHIP, "bazi-relationship", "Tình cảm", "Cách ở trong quan hệ gần"),
    (pi.TOPIC_FAMILY, "bazi-family", "Gia đình", "Quan hệ với người thân"),
    (pi.TOPIC_SOCIAL, "bazi-social", "Quan hệ xã hội", "Ở giữa bạn bè và cộng sự"),
    (pi.TOPIC_INNER_LIFE, "bazi-inner", "Nội tâm", "Đời sống bên trong"),
    (pi.TOPIC_HEALTH, "bazi-health", "Sức khỏe", "Cách chịu áp lực và giữ sức"),
)

CARD_TITLES = {CARD_OVERVIEW: "Bát Tự tổng quan", CARD_PERIOD: "Đại vận Bát Tự",
               CARD_YEAR: "Năm hiện tại"}
CARD_TITLES.update({cid: title for _t, cid, title, _e in TOPIC_CARDS})

CARD_ORDER = ((CARD_OVERVIEW,) + tuple(cid for _t, cid, _ti, _e in TOPIC_CARDS)
              + (CARD_PERIOD, CARD_YEAR))

CTA_DEEP = "Xem luận giải Bát Tự"
CTA_TECHNICAL = "Xem cơ sở Bát Tự"

SECTION_ID = "bazi"
SECTION_TITLE = "Bát Tự"
SECTION_LEDE = "Hệ Bát Tự, đọc thành một bản luận riêng."

_METHOD = [
    "Thập thần: BAZI_TEN_GODS_CANONICAL_v1.0 (khoá).",
    "Sức nhật chủ và thập thần: BAZI_STRENGTH_CANONICAL_v1.0 (khoá).",
    f"Trạng thái kỹ thuật: {bst.STATES_VERSION}.",
    f"Tổng hợp chủ đề: {bsy.SYNTHESIS_VERSION}.",
    f"Giai đoạn: {bpd.PERIOD_POLICY_REF}.",
]


def _card(card_id: str, *, eyebrow: str, headline_sources, reading_sources, strengths, watchouts,
          deep_body: dict, evidence: dict) -> dict:
    return {
        "id": card_id,
        "title": CARD_TITLES[card_id],
        "eyebrow": eyebrow,
        "collapsed": cards.collapse(headline_sources=headline_sources,
                                    reading_sources=reading_sources, strengths=strengths,
                                    watchouts=watchouts, cta=CTA_DEEP),
        "deep": deep_body,
        "evidence": evidence,
    }


def _deep(*, luan_giai=(), mat_thuan=(), luu_y=(), thuc_te=(), noi_gon=(), limitations=(),
          status_note: str = "") -> dict:
    body = cards.deep(luan_giai=luan_giai, mat_thuan=mat_thuan, diem_can_luu_y=luu_y,
                      thuc_hanh=thuc_te, noi_gon=noi_gon, status_note=status_note,
                      cta=CTA_TECHNICAL)
    # Limitations render where the reader meets them. A limitation that renders nowhere is a field.
    body["gioiHanTitle"] = "Giới hạn của phần này"
    body["gioiHan"] = [" ".join((t or "").split()) for t in limitations if t]
    # The Tử Vi cross-check block belongs to the Tử Vi cards; a Bát Tự card carrying one would be
    # the same comparison printed twice, from the side that is not doing the comparing.
    body.pop("bazi", None)
    return body


def _evidence(title: str, groups: list[dict]) -> dict:
    groups = [g for g in groups if g.get("lines")]
    return {
        "available": bool(groups),
        "label": CTA_TECHNICAL,
        "title": f"Cơ sở Bát Tự — {title}",
        "intro": ("Phần dưới là dữ kiện kỹ thuật của Bát Tự cho thẻ này, giữ nguyên như bộ máy "
                  "tính ra."),
        "groups": groups,
        "methodTitle": "Quy tắc và phiên bản",
        "method": list(_METHOD),
    }


def _pillars_group(chart: dict) -> dict:
    lines = []
    for pillar in chart.get("pillars") or ():
        chi = str(pillar.get("chi") or "")
        index = st.CHI.index(chi) if chi in st.CHI else -1
        hidden = [st.CAN[i] for i in st.TANG_CAN.get(index, ())] if index >= 0 else []
        lines.append(f"{pillar.get('label')}: {pillar.get('name')}"
                     + (f" — tàng can {', '.join(hidden)}" if hidden else ""))
    return {"title": "Tứ trụ và tàng can", "lines": lines}


def _gates_group(states: dict) -> dict:
    day = (states or {}).get("dayMaster") or {}
    lines = [f"Nhật chủ {day.get('stem', '')} — hành {day.get('element', '')}, "
             f"trạng thái mùa: {day.get('seasonalStateVi', '')}."]
    for gate in day.get("gates") or ():
        mark = "đạt" if gate.get("passed") else "không đạt"
        lines.append(f"{gate.get('label', gate.get('id', ''))} — {mark}: {gate.get('evidence', '')}")
    lines.append(f"Kết luận sức nhật chủ: {day.get('strengthVerdictVi', '')} "
                 f"({day.get('gatesPassed', 0)}/{day.get('gatesTotal', 3)} điều kiện).")
    return {"title": "Bằng chứng sức nhật chủ", "lines": lines}


def _groups_group(states: dict) -> dict:
    lines = []
    for gid, state in ((states or {}).get("groups") or {}).items():
        lines.append(f"{state.get('groupVi', gid)} (hành {state.get('element', '')}): "
                     f"{state.get('prominenceVi', '')} — sức {state.get('strengthVerdictVi', '')}, "
                     f"trạng thái mùa {state.get('seasonalStateVi', '')}.")
    return {"title": "Thập thần theo nhóm", "lines": lines}


def _elements_group(states: dict) -> dict:
    lines = []
    for element, state in ((states or {}).get("elements") or {}).items():
        lines.append(f"{element}: {state.get('count', 0)} lần trong tứ trụ và tàng can — "
                     f"{state.get('presenceVi', state.get('presence', ''))}.")
    return {"title": "Phân bố ngũ hành", "lines": lines}


def _overview_card(chart: dict, built: dict) -> dict:
    overview = built.get("overview") or {}
    states = built.get("states") or {}
    reading = list(overview.get("reading") or [])
    note = str(overview.get("structureNoteVi") or "")
    dung_than = overview.get("dungThan") or {}
    status_note = ""
    dung_than_lines: list[str] = []
    if str(dung_than.get("verdict") or "") == bst.DUNG_THAN_NOT_READY:
        # §10 — the gate is reported where a reader can see it, not hidden in a config payload. But
        # the approved note mixes two registers: two sentences addressed to the reader ("this reading
        # does not conclude a dụng thần", "the rest still reads normally") and one addressed to an
        # engineer ("the engine has no deterministic method for it"). The third is methodology, the
        # levels 1–2 lint says so, and the lint is right — so the note is **split by the existing
        # classifier** rather than reworded or suppressed. Reader sentences go on the card; the whole
        # note, including the methodology, goes to level 3 where methodology belongs.
        note = str(dung_than.get("noteVi") or "")
        label = str(dung_than.get("labelVi") or "")
        reader_lines = [s for s in user_copy.sentences(note) if user_copy.is_user_facing(s)]
        status_note = " ".join(reader_lines).strip()
        dung_than_lines = [line for line in (label, note) if line]

    body = _deep(luan_giai=reading, mat_thuan=overview.get("strengths") or (),
                 luu_y=overview.get("watchouts") or (),
                 noi_gon=[overview.get("headline", "")],
                 limitations=[note] if note else (), status_note=status_note)
    evidence = _evidence(CARD_TITLES[CARD_OVERVIEW],
                         [_pillars_group(chart), _gates_group(states), _groups_group(states),
                          _elements_group(states),
                          {"title": "Dụng Thần", "lines": dung_than_lines}])
    eyebrow = (f"{overview.get('dayMasterLabelVi', 'Nhật chủ')}: "
               f"{overview.get('dayMasterVi', '')} · "
               f"{overview.get('stateLabelVi', 'Trạng thái')}: {overview.get('stateVi', '')}")
    return _card(CARD_OVERVIEW, eyebrow=eyebrow,
                 headline_sources=[overview.get("headline", "")], reading_sources=reading,
                 strengths=overview.get("strengths") or (),
                 watchouts=overview.get("watchouts") or (),
                 deep_body=body, evidence=evidence)


def _key(text: str) -> str:
    return " ".join((text or "").split()).casefold()


def _prefer_new(lines, used: set[str]):
    """The lines a reader has not already met on an earlier card, or all of them if none are new.

    The shipped synthesis leads several topics with the same day-master-strength paragraph, which is
    correct — that rule really does feed every topic. As a *feed* it reads as one card printed five
    times, which is the generic output §33 forbids, and a reader who scrolls past five identical
    openings stops reading the sixth.

    **The comparison is per sentence, not per block**, and that is the whole trick. A block is a
    whole approved paragraph; the collapsed face renders the first sentence or two of it. Comparing
    blocks therefore finds no duplicate at all while the reader sees nothing but duplicates — which
    is exactly what the first version of this function did. So each block is split with the same
    splitter :mod:`fate_reader.cards` uses, seen sentences are dropped, and what is passed on is the
    remaining sentences as blocks of their own.

    This is presentation, not interpretation: nothing is rewritten and nothing is dropped from level
    2, where the full approved reading still renders. The fallback matters — a card whose every
    sentence has been seen keeps its own lines rather than rendering empty, because a blank card is a
    worse answer than a repeated one.
    """
    fresh: list[str] = []
    for block in lines or ():
        for sentence in user_copy.sentences(block):
            clean = " ".join(sentence.split())
            if clean and _key(clean) not in used:
                fresh.append(clean)
    return fresh or list(lines)


def _interactions_group(firings) -> dict:
    """§9's approved interactions as level-3 evidence — each with the condition that fired it.

    The condition travels with the interaction rather than being described in prose, because §9's
    requirement is not "say two groups interact", it is that the interaction have *explicit
    deterministic technical conditions*. A reader at level 3 can therefore check the claim: both
    groups reached ``có mặt`` or better under the locked strength ruleset, and here are their gate
    counts.
    """
    lines = []
    for firing in firings:
        lines.append(f"{firing.title_vi} — điều kiện: {firing.rule.condition_vi} "
                     f"({' · '.join(firing.evidence_vi)})")
    return {"title": "Tương tác thập thần đã duyệt", "lines": lines}


def _topic_card(card_id: str, eyebrow: str, synth: dict | None, states: dict,
                used: set[str], interactions=()) -> dict | None:
    """One topic card. ``None`` when the synthesis had nothing approved to say about that topic.

    ``synth`` is the dict form :func:`fate_reader.bazi_synthesis.reading` publishes, not the
    dataclass — the reading and the API route already agree on that shape, and re-synthesising to get
    the dataclass would build the same interpretation twice per request.

    **The interaction leads the body, before the synthesis explanation** (§9 + §34), and the ordering
    is the card's distinctiveness rather than a preference. ``explanation`` opens with the day-master
    strength rule on every topic, because strength is the lead of the whole reading and the engine is
    frozen — so a card led by the explanation gives Tính cách, Sự nghiệp and Tài chính the same
    opening two sentences. The interaction is selected *per topic*, so putting it first is what makes
    the topic cards read differently while still quoting only approved text.
    """
    if not synth or not synth.get("inputInterpretationClaimIds"):
        return None
    explanation = list(synth.get("explanation") or ())
    if not explanation:
        return None

    relevant = [f for f in interactions if synth.get("topicId") in f.topic_ids]
    # Several interactions legitimately claim one topic, so "the first in registry order" hands
    # three cards the identical paragraph — the same flattening, one level down. The one chosen is
    # whose declared dimensions overlap most with what *this topic* led with; ties by rule id, so the
    # choice is reproducible.
    lead_dims = set(tuple(synth.get("dimensions") or ())[:3])
    relevant.sort(key=lambda f: (-len(lead_dims & set(f.dimensions)), f.rule_id))

    lead_lines = ([f"{relevant[0].title_vi}: {relevant[0].meaning_vi}"] if relevant else [])
    strengths = (tuple(relevant[0].positive_expression_vi[:1]) if relevant else ()) \
        + tuple(synth.get("strengths") or ())
    challenges = (tuple(relevant[0].risk_expression_vi[:1]) if relevant else ()) \
        + tuple(synth.get("challenges") or ())
    limitations = ([relevant[0].limitations_vi] if relevant else [])

    body = _deep(luan_giai=lead_lines + explanation, mat_thuan=strengths, luu_y=challenges,
                 thuc_te=tuple(synth.get("practicalExpression") or ()),
                 limitations=limitations,
                 # The thesis leads the card's face, so it has to exist in the card's own body too:
                 # §29's semantic-drift check requires every collapsed line to be verbatim text the
                 # expanded card also carries, and a headline that appears nowhere below it is a
                 # sentence the reader cannot get back to.
                 noi_gon=(synth.get("thesis", ""),) + tuple(synth.get("summary") or ()))
    groups = [_groups_group(states), _elements_group(states)]
    if relevant:
        groups.append(_interactions_group(relevant))
    evidence = _evidence(CARD_TITLES[card_id], groups)
    card = _card(card_id, eyebrow=eyebrow, headline_sources=[synth.get("thesis", "")],
                 reading_sources=_prefer_new(lead_lines + explanation, used),
                 strengths=_prefer_new(strengths, used),
                 watchouts=_prefer_new(challenges, used), deep_body=body, evidence=evidence)
    _remember(card, used)
    return card


def _remember(card: dict, used: set[str]) -> None:
    for line in cards.collapsed_text(card):
        used.add(_key(line))


def _period_card(card_id: str, period, chart: dict, states: dict) -> dict | None:
    if period is None or period.is_empty:
        return None
    span = (f"{period.start_year}–{period.end_year}"
            if period.end_year > period.start_year else str(period.start_year))
    body = _deep(luan_giai=period.explanation, mat_thuan=period.opportunities,
                 luu_y=period.pressures, thuc_te=period.practical_expression,
                 noi_gon=[period.summary], limitations=period.limitations)
    evidence = _evidence(CARD_TITLES[card_id],
                         [{"title": "Dữ kiện giai đoạn", "lines": list(period.technical)},
                          _pillars_group(chart)])
    return _card(card_id, eyebrow=f"{period.name} · {span}",
                 headline_sources=[period.thesis], reading_sources=list(period.explanation),
                 strengths=period.opportunities, watchouts=period.pressures,
                 deep_body=body, evidence=evidence)


def build(chart: dict) -> dict:
    """The Bát Tự reading for one chart, as a feed section of cards.

    Pure function of the chart, like everything else on this path, so two calls return the same
    bytes and the section can be cached with the reading it belongs to.
    """
    built = bsy.reading(chart)
    topics = built.get("topics") or {}
    states = built.get("states") or {}
    periods = bpd.periods(chart)
    # §9 — the approved ten-god interactions this chart licenses. Often empty, and that is the right
    # answer for a chart with one loud group; a registry that fired on every chart would be saying
    # nothing about any of them.
    interactions = bix.evaluate(chart, states)

    out = [_overview_card(chart, built)]
    used: set[str] = set()
    _remember(out[0], used)
    for topic_id, card_id, _title, eyebrow in TOPIC_CARDS:
        out.append(_topic_card(card_id, eyebrow, topics.get(topic_id), states, used, interactions))
    out.append(_period_card(CARD_PERIOD, periods.get("period"), chart, states))
    out.append(_period_card(CARD_YEAR, periods.get("year"), chart, states))

    out = [card for card in out if card]
    order = {cid: index for index, cid in enumerate(CARD_ORDER)}
    out.sort(key=lambda c: order.get(c["id"], 99))
    return {
        "id": SECTION_ID,
        "title": SECTION_TITLE,
        "lede": SECTION_LEDE,
        "cards": out,
        "cardIds": [c["id"] for c in out],
        "dungThan": (built.get("overview") or {}).get("dungThan", {}),
        "interactions": [f.to_dict() for f in interactions],
        "policyRefs": [built.get("policyRef", ""), built.get("synthesisVersion", ""),
                       bpd.PERIOD_POLICY_REF, bix.INTERACTION_POLICY_REF],
    }


def reader_text(reading: dict) -> list[str]:
    """Every reader-visible string in the Bát Tự section. What the safety sweep reads."""
    out: list[str] = [reading.get("lede", "")]
    for card in reading.get("cards") or ():
        out.extend(cards.collapsed_text(card))
        body = card.get("deep") or {}
        for key in ("luanGiai", "matThuan", "diemCanLuuY", "thucHanh", "noiGon", "gioiHan"):
            out.extend(body.get(key) or [])
        if body.get("statusNote"):
            out.append(body["statusNote"])
    return [t for t in out if t]
