"""Compatibility comparison of two tử vi charts — the *tương hợp / xung khắc* between them.

Fate Reader can compare the chart a user just cast against a chart another account has saved, and
show where the two are in harmony and where they clash. This module is the deterministic heart of
that: pure maths over the classical Vietnamese relationships — ngũ hành tương sinh / tương khắc
between the two bản mệnh, the year-branch (địa chi) tam hợp / lục hợp / lục xung / lục hại, how each
person's ngũ hành balance complements the other, and the two Mệnh palaces' positions. It needs no
network and never fails for want of a service, so a comparison always renders even when the AI
narrative (``llm.compare_charts``) is unavailable.

The result is already localised to the caller's language ("vi" default, "en"), mirroring how the
rest of the app returns user-facing text, so the client just renders it.
"""

from __future__ import annotations

# Earthly branches (địa chi), index 0 = Tý … 11 = Hợi.
_CHI = ["Tý", "Sửu", "Dần", "Mão", "Thìn", "Tỵ", "Ngọ", "Mùi", "Thân", "Dậu", "Tuất", "Hợi"]
_CHI_EN = ["Rat", "Ox", "Tiger", "Cat", "Dragon", "Snake",
           "Horse", "Goat", "Monkey", "Rooster", "Dog", "Pig"]

# The five elements (ngũ hành) and their two classical cycles.
_ELEMENTS = ("Kim", "Mộc", "Thủy", "Hỏa", "Thổ")
_ELEMENT_EN = {"Kim": "Metal", "Mộc": "Wood", "Thủy": "Water", "Hỏa": "Fire", "Thổ": "Earth"}
# X sinh Y (X generates Y).
_SINH = {"Mộc": "Hỏa", "Hỏa": "Thổ", "Thổ": "Kim", "Kim": "Thủy", "Thủy": "Mộc"}
# X khắc Y (X overcomes Y).
_KHAC = {"Mộc": "Thổ", "Thổ": "Thủy", "Thủy": "Hỏa", "Hỏa": "Kim", "Kim": "Mộc"}

# Tam hợp — the four three-branch harmony triangles.
_TAM_HOP = [
    frozenset({8, 0, 4}),   # Thân – Tý – Thìn (Thủy cục)
    frozenset({2, 6, 10}),  # Dần – Ngọ – Tuất (Hỏa cục)
    frozenset({5, 9, 1}),   # Tỵ – Dậu – Sửu (Kim cục)
    frozenset({11, 3, 7}),  # Hợi – Mão – Mùi (Mộc cục)
]
# Lục hợp — the six harmony pairs.
_LUC_HOP = [
    frozenset({0, 1}), frozenset({2, 11}), frozenset({3, 10}),
    frozenset({4, 9}), frozenset({5, 8}), frozenset({6, 7}),
]
# Lục hại — the six harm pairs.
_LUC_HAI = [
    frozenset({0, 7}), frozenset({1, 6}), frozenset({2, 5}),
    frozenset({3, 4}), frozenset({8, 11}), frozenset({9, 10}),
]


def _t(vi: str, en: str, lang: str) -> str:
    return en if lang == "en" else vi


def _norm_lang(lang: str) -> str:
    return "en" if str(lang or "").strip().lower().startswith("en") else "vi"


def _element(chart: dict) -> str | None:
    ban = (chart or {}).get("banMenh") or {}
    el = ban.get("element")
    return el if el in _ELEMENTS else None


def _year_branch(chart: dict) -> int | None:
    """The year branch (địa chi năm sinh), read off the year pillar of the bát tự."""
    for pillar in (chart or {}).get("pillars") or []:
        if isinstance(pillar, dict) and pillar.get("label") in ("Năm", "Year"):
            idx = pillar.get("chiIndex")
            if isinstance(idx, int) and 0 <= idx < 12:
                return idx
    pillars = (chart or {}).get("pillars") or []
    if pillars and isinstance(pillars[0], dict):
        idx = pillars[0].get("chiIndex")
        if isinstance(idx, int) and 0 <= idx < 12:
            return idx
    return None


def _menh_branch(chart: dict) -> int | None:
    menh = (chart or {}).get("menh") or {}
    idx = menh.get("branch")
    return idx if isinstance(idx, int) and 0 <= idx < 12 else None


def _counts(chart: dict) -> dict:
    balance = (chart or {}).get("elementBalance") or {}
    counts = balance.get("counts")
    if isinstance(counts, dict):
        return {k: int(v) for k, v in counts.items() if k in _ELEMENTS and isinstance(v, (int, float))}
    return {}


def _chi_name(idx: int, lang: str) -> str:
    return _CHI_EN[idx] if lang == "en" else _CHI[idx]


def _el_name(el: str, lang: str) -> str:
    return _ELEMENT_EN.get(el, el) if lang == "en" else el


# --- Signals, not points ---------------------------------------------------------------------
#
# **Rule 0 of the ruleset refactor: no invented scalar may stand in for cát–hung.** This module used
# to add up weights (tam hợp +20, lục hại −12, tương khắc −18) into a 5–98 tally and pick the verdict
# band from the number. The number was never shown — but it decided the headline, and nothing could
# justify why a trine is worth exactly twenty. Each relationship now emits a **named signal**, and
# the verdict is chosen by a declared precedence over the *classes of signal present* (see
# :func:`_verdict`). Nothing is summed, nothing is weighted, and every band is reproducible by
# reading the signals off the result.

SIGNAL_NONE = ""
SIGNAL_ELEMENT_SAME = "ELEMENT_SAME"
SIGNAL_ELEMENT_GENERATING = "ELEMENT_GENERATING"
SIGNAL_ELEMENT_OVERCOMING = "ELEMENT_OVERCOMING"
SIGNAL_ELEMENT_COMPLEMENT = "ELEMENT_COMPLEMENT"
SIGNAL_BRANCH_SAME = "BRANCH_SAME"
SIGNAL_BRANCH_TAM_HOP = "BRANCH_TAM_HOP"
SIGNAL_BRANCH_LUC_HOP = "BRANCH_LUC_HOP"
SIGNAL_BRANCH_LUC_XUNG = "BRANCH_LUC_XUNG"
SIGNAL_BRANCH_LUC_HAI = "BRANCH_LUC_HAI"
SIGNAL_MENH_SAME = "MENH_SAME"
SIGNAL_MENH_HARMONY = "MENH_HARMONY"
SIGNAL_MENH_XUNG = "MENH_XUNG"

#: A trine, a lục hợp or a generating cycle — the relationships a reading may lead with.
_STRONG_HARMONY = frozenset({SIGNAL_BRANCH_TAM_HOP, SIGNAL_BRANCH_LUC_HOP, SIGNAL_ELEMENT_GENERATING})
#: Real but secondary support.
_SUPPORTING_HARMONY = frozenset(
    {SIGNAL_ELEMENT_SAME, SIGNAL_ELEMENT_COMPLEMENT, SIGNAL_MENH_SAME, SIGNAL_MENH_HARMONY}
)
#: A direct clash of the two charts' cores.
_HARD_CONFLICT = frozenset({SIGNAL_BRANCH_LUC_XUNG, SIGNAL_ELEMENT_OVERCOMING})
#: Friction that is real but does not, on its own, define the pairing.
_SOFT_CONFLICT = frozenset({SIGNAL_BRANCH_LUC_HAI, SIGNAL_MENH_XUNG})


def _element_points(ea: str | None, eb: str | None, lang: str,
                    harmonies: list, conflicts: list) -> str:
    """Name and describe the two bản mệnh's ngũ hành relationship — as a signal, not a score."""
    if not ea or not eb:
        return SIGNAL_NONE
    na, nb = _el_name(ea, lang), _el_name(eb, lang)
    if ea == eb:
        harmonies.append(_t(
            f"Cùng hành {na}: hai người có bản mệnh tương đồng, dễ đồng cảm và thấu hiểu nhau.",
            f"Both are of the {na} element: kindred natures that empathise and understand each other easily.",
            lang))
        return SIGNAL_ELEMENT_SAME
    if _SINH.get(ea) == eb or _SINH.get(eb) == ea:
        giver, taker = (ea, eb) if _SINH.get(ea) == eb else (eb, ea)
        harmonies.append(_t(
            f"Tương sinh: hành {_el_name(giver, lang)} sinh hành {_el_name(taker, lang)}, "
            f"một người nuôi dưỡng và nâng đỡ người kia.",
            f"Generating cycle: {_el_name(giver, lang)} nourishes {_el_name(taker, lang)}, "
            f"so one naturally supports and lifts the other.",
            lang))
        return SIGNAL_ELEMENT_GENERATING
    if _KHAC.get(ea) == eb or _KHAC.get(eb) == ea:
        strong, weak = (ea, eb) if _KHAC.get(ea) == eb else (eb, ea)
        conflicts.append(_t(
            f"Tương khắc: hành {_el_name(strong, lang)} khắc hành {_el_name(weak, lang)}, "
            f"dễ có va chạm nếu không biết nhường nhịn.",
            f"Overcoming cycle: {_el_name(strong, lang)} restrains {_el_name(weak, lang)}, "
            f"which can cause friction unless both give ground.",
            lang))
        return SIGNAL_ELEMENT_OVERCOMING
    return SIGNAL_NONE


def _branch_points(ba: int | None, bb: int | None, lang: str,
                   harmonies: list, conflicts: list, neutral: list) -> str:
    """Name and describe the year-branch (con giáp) relationship."""
    if ba is None or bb is None:
        return SIGNAL_NONE
    pair = frozenset({ba, bb})
    na, nb = _chi_name(ba, lang), _chi_name(bb, lang)
    if ba == bb:
        neutral.append(_t(
            f"Cùng tuổi {na}: chung nhịp sống và cách nhìn, nhưng cũng dễ giống nhau ở điểm yếu.",
            f"Same {na} sign: a shared rhythm and outlook, though they can share the same blind spots too.",
            lang))
        return SIGNAL_BRANCH_SAME
    if pair in _TAM_HOP:
        harmonies.append(_t(
            f"Tam hợp ({na} – {nb}): một trong những bộ hợp mạnh nhất, dễ tin tưởng và hỗ trợ nhau lâu dài.",
            f"Tam hợp trine ({na} – {nb}): one of the strongest harmonies — lasting trust and mutual support.",
            lang))
        return SIGNAL_BRANCH_TAM_HOP
    if pair in _LUC_HOP:
        harmonies.append(_t(
            f"Lục hợp ({na} – {nb}): hai con giáp hợp nhau, phối hợp ăn ý trong đời thường.",
            f"Lục hợp harmony ({na} – {nb}): a compatible pair that works well together day to day.",
            lang))
        return SIGNAL_BRANCH_LUC_HOP
    if abs(ba - bb) == 6:
        conflicts.append(_t(
            f"Lục xung ({na} – {nb}): hai tuổi xung nhau, quan điểm dễ trái chiều, cần kiên nhẫn dung hoà.",
            f"Lục xung clash ({na} – {nb}): opposing signs whose views often differ — patience and balance are needed.",
            lang))
        return SIGNAL_BRANCH_LUC_XUNG
    if pair in _LUC_HAI:
        conflicts.append(_t(
            f"Lục hại ({na} – {nb}): dễ có hiểu lầm ngấm ngầm, nên thẳng thắn để tránh tổn thương.",
            f"Lục hại harm ({na} – {nb}): prone to quiet misunderstandings — candour helps avoid hurt.",
            lang))
        return SIGNAL_BRANCH_LUC_HAI
    return SIGNAL_NONE


def _balance_points(ca: dict, cb: dict, lang: str, harmonies: list) -> str:
    """Whether either chart supplies the element the other most lacks (bổ khuyết)."""
    if not ca or not cb:
        return SIGNAL_NONE
    found = SIGNAL_NONE
    for owner_counts, other_counts, who_vi, who_en in (
        (ca, cb, "Người kia", "The other chart"),
        (cb, ca, "Bạn", "Your chart"),
    ):
        # The element `owner` has least of; does `other` carry it in strength?
        weakest = min(_ELEMENTS, key=lambda e: owner_counts.get(e, 0))
        if owner_counts.get(weakest, 0) <= 1 and other_counts.get(weakest, 0) >= 2:
            harmonies.append(_t(
                f"Bổ khuyết ngũ hành: {who_vi.lower()} dồi dào hành {_el_name(weakest, lang)} — "
                f"thứ mà lá số còn lại thiếu, giúp cân bằng cho nhau.",
                f"Elemental complement: {who_en.lower()} is rich in {_el_name(weakest, lang)}, "
                f"the element the other lacks — they balance each other.",
                lang))
            # Both directions are the *same* kind of support, so the second one adds a reason, not a
            # bigger number. That distinction is the whole point of dropping the tally.
            found = SIGNAL_ELEMENT_COMPLEMENT
    return found


def _menh_points(ma: int | None, mb: int | None, lang: str,
                 harmonies: list, conflicts: list) -> str:
    """The two Mệnh palaces' branch relationship, as a signal."""
    if ma is None or mb is None:
        return SIGNAL_NONE
    pair = frozenset({ma, mb})
    na, nb = _chi_name(ma, lang), _chi_name(mb, lang)
    if ma == mb:
        harmonies.append(_t(
            f"Cung Mệnh đồng vị ({na}): cách an thân lập mệnh gần gũi, dễ chia sẻ giá trị sống.",
            f"Mệnh palaces align ({na}): similar core dispositions and shared values.",
            lang))
        return SIGNAL_MENH_SAME
    if pair in _LUC_HOP or pair in _TAM_HOP:
        harmonies.append(_t(
            f"Cung Mệnh hợp vị ({na} – {nb}): hướng đi trong đời của hai người bổ trợ cho nhau.",
            f"Mệnh palaces in harmony ({na} – {nb}): life directions that reinforce one another.",
            lang))
        return SIGNAL_MENH_HARMONY
    if abs(ma - mb) == 6:
        conflicts.append(_t(
            f"Cung Mệnh xung vị ({na} – {nb}): mục tiêu sống đôi khi ngược chiều, cần tôn trọng khác biệt.",
            f"Mệnh palaces oppose ({na} – {nb}): life goals may pull in different directions — respect the difference.",
            lang))
        return SIGNAL_MENH_XUNG
    return SIGNAL_NONE


def _verdict(signals: set[str], lang: str) -> str:
    """The qualitative band, chosen by a declared precedence over signal *classes*.

    Read top to bottom; the first rule that holds wins. There is no arithmetic here on purpose —
    "two harmonies outweigh one clash" is exactly the kind of invented weighting that made the old
    5–98 tally indefensible, and a reader can now check the verdict by looking at which named
    relationships the comparison found.
    """
    strong = bool(signals & _STRONG_HARMONY)
    supporting = bool(signals & _SUPPORTING_HARMONY)
    hard = bool(signals & _HARD_CONFLICT)
    soft = bool(signals & _SOFT_CONFLICT)

    if hard and not (strong or supporting):
        return _t("Nhiều thử thách", "Challenging", lang)
    if hard:
        return _t("Cần dung hoà", "Needs balancing", lang)
    if strong and not soft:
        return _t("Rất hợp", "Highly compatible", lang)
    if strong or (supporting and not soft):
        return _t("Khá hợp", "Quite compatible", lang)
    return _t("Tương đối hài hoà", "Fairly harmonious", lang)


def compare(chart_a: dict, chart_b: dict, lang: str = "vi") -> dict:
    """Compare two charts and return a localised ``{verdict, harmonies, conflicts, neutral,
    summary}`` describing their tương hợp / xung khắc.

    ``chart_a`` is the current (viewer's) chart, ``chart_b`` the other account's saved chart.
    ``harmonies``, ``conflicts`` and ``neutral`` are the concrete classical relationships behind the
    pairing — the grounded reasons a reader can check. ``verdict`` is a qualitative headline ("Khá
    hợp"/"Quite compatible") summarising the balance of those reasons.

    There is deliberately **no numeric compatibility percentage and no hidden tally**. The old 5–98
    score was an ungrounded weighting of the relationships (why is a tam hợp worth +20 and a lục hại
    −12?), and keeping it "only to pick the band" kept the invention while hiding it. Each
    relationship now emits a named signal and :func:`_verdict` chooses the band from which *classes*
    of signal are present — the reasons are the answer, and the verdict is checkable against them.

    ``signals`` is returned too, so a caller (or a test) can see exactly what the verdict was built
    from.
    """
    lang = _norm_lang(lang)
    harmonies: list[str] = []
    conflicts: list[str] = []
    neutral: list[str] = []

    signals = {
        _element_points(_element(chart_a), _element(chart_b), lang, harmonies, conflicts),
        _branch_points(_year_branch(chart_a), _year_branch(chart_b), lang,
                       harmonies, conflicts, neutral),
        _balance_points(_counts(chart_a), _counts(chart_b), lang, harmonies),
        _menh_points(_menh_branch(chart_a), _menh_branch(chart_b), lang, harmonies, conflicts),
    }
    signals.discard(SIGNAL_NONE)

    verdict = _verdict(signals, lang)
    if not harmonies and not conflicts:
        neutral.append(_t(
            "Hai lá số không có điểm hợp hay xung nổi bật — một mối quan hệ trung tính, tuỳ ở cách vun đắp.",
            "The two charts show no strong harmony or clash — a neutral pairing that is what you make of it.",
            lang))

    summary = _t(
        f"Tổng quan: {verdict}. "
        f"{len(harmonies)} điểm tương hợp, {len(conflicts)} điểm xung khắc.",
        f"Overall: {verdict}. "
        f"{len(harmonies)} point(s) of harmony, {len(conflicts)} point(s) of conflict.",
        lang)

    return {
        "verdict": verdict,
        "harmonies": harmonies,
        "conflicts": conflicts,
        "neutral": neutral,
        "summary": summary,
        # The named relationships the verdict was chosen from — no score, just what was found.
        "signals": sorted(signals),
    }
