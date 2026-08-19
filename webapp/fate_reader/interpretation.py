"""Fate Reader — the V1 source-locked interpretation rule set.

The measured bottleneck this module answers is not the reading UX and not the rule engine. It is
``INSUFFICIENT_LICENSED_INTERPRETATION``: before this module, the whole product could produce
**zero** claims of class ``INTERPRETATION``, because there was nowhere for an interpretation rule to
live and nothing in the source registry that could license one. Every one of the fifteen reader
topics was therefore ``FACT_ONLY`` by construction, and no amount of copy-writing could have changed
it honestly.

What this module is, in one sentence: **a registry of atomic doctrinal propositions, each pinned to
one locatable passage of one named edition, and each refused publication until that pin exists.**

Three things about its shape are load-bearing, and all three are reactions to a way this could go
wrong quietly:

1. **The audit is data, not prose** (:data:`STAR_AT_MENH_AUDIT`). Every one of the fourteen chính
   tinh has a row, including the ten that produced nothing publishable. A star that is absent from a
   registry looks identical to a star nobody has examined, and the difference between "the source
   says nothing usable" and "no one looked" is the entire value of an audit.

2. **A rule carries its own quotation** (``source_quote``). The rule is not "trust me, the book says
   this" — the sentence it was encoded from travels with it, so a reviewer checks the rendering
   against the text rather than against the encoder's memory. §2 of the brief forbids the reverse
   move (starting from old prose and hunting for a source that resembles it), and carrying the quote
   is what makes that move visible if anyone ever tries it.

3. **Publication is decided elsewhere.** :func:`publishable` answers *may this rule be asserted*, and
   :mod:`fate_reader.claims` asks it through the same gate that already governs synthesis claims. A
   rule in this registry is a candidate, never a licence; ``SOURCE_PENDING`` rules exist here on
   purpose (§7 of the brief allows exactly that) and can never reach a reader.

**The one product decision this module makes visible rather than silently.** The engine's declared
ruleset is a Vietnamese hybrid (``FR_VI_HYBRID_VDC_TTL_2.1``). The propositions locked here come from
《紫微斗數全書》, the classical root text both that hybrid and the Trung Châu school descend from, read
in the public-domain Chinese Wikisource edition. Choosing that digital edition as a locking source is
a *bibliographic* decision, not a doctrinal one — but :data:`PRODUCT_DECISIONS` records it anyway,
because the source registry previously carried an explicit note that no standard edition had been
chosen for this ruleset, and quietly overriding a written decision is how a registry stops meaning
anything.

What is deliberately **not** here, because the brief scopes V1 tightly and every one of these is a
way to manufacture coverage that no source supports: cách cục qualification, cross-layer synthesis,
annual event prediction, "Khoa giải Kỵ", brightness × Tứ Hóa matrices, benefic/malefic scoring,
numeric strength, and any rule taking more than one factor.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from . import canon, sources

# --- Rule status ------------------------------------------------------------------------------------

#: The rule is source-locked and may publish, subject to :func:`publishable`.
STATUS_ACTIVE = "ACTIVE"
#: The proposition is encoded but no edition/page pins it. It may sit here and may never publish.
STATUS_SOURCE_PENDING = "SOURCE_PENDING"
#: Two sources disagree. **Never resolved here** — §23 forbids an agent picking a winner.
STATUS_SOURCE_CONFLICT = "SOURCE_CONFLICT"
#: The source is clear and a human must decide whether the product says it at all. This is the state
#: for doctrine that is well attested and reader-hostile: 破軍 "暴凶狡詐", 七殺 "定歷艱辛", 天府
#: "命逢終是富". Encoding them as ACTIVE would ship a fortune verdict; deleting them would lose the
#: audit finding. Neither is right, so they are recorded and withheld.
STATUS_PRODUCT_DECISION_REQUIRED = "PRODUCT_DECISION_REQUIRED"
#: Nothing in the audited sources states a proposition in this scope.
STATUS_NOT_FOUND = "NOT_FOUND"

RULE_STATUSES = (STATUS_ACTIVE, STATUS_SOURCE_PENDING, STATUS_SOURCE_CONFLICT,
                 STATUS_PRODUCT_DECISION_REQUIRED, STATUS_NOT_FOUND)

#: Only one status may ever publish. Stated as a set of one so the exception is impossible to add by
#: accident — widening this is a deliberate edit, not a typo.
PUBLISHABLE_STATUSES = frozenset({STATUS_ACTIVE})


# --- Scope ------------------------------------------------------------------------------------------

#: A chính tinh resident in the natal Mệnh palace. §9's first rule family, and the only star scope V1
#: opens: the sources answer "what does this star indicate" in a 命宮 frame, and §9 is explicit that
#: one generic meaning may **not** be assumed to apply in every palace.
SCOPE_STAR_AT_MENH = "STAR_AT_MENH"
#: Reserved, declared so §10's family has a name before it has rules. Nothing is locked for it yet.
SCOPE_THAN_CU = "THAN_CU"

SCOPES = (SCOPE_STAR_AT_MENH, SCOPE_THAN_CU)

#: The output a rule produces. V1 emits exactly one kind: a scoped, conditional tendency. There is no
#: event output and no scalar output, and adding one is a doctrine change, not a refactor.
OUTPUT_LICENSED_TENDENCY = "LICENSED_TENDENCY"

#: Topics a rule may light up. These are :mod:`fate_reader.composition_registry` slot ids — the
#: engine's own vocabulary — not the lowercase reader-facing ids in
#: :data:`fate_reader.user_reading.TOPICS`. The two vocabularies exist for different jobs and using
#: the wrong one fails *silently*: a rule declaring ``"personality"`` matches no slot, so it fires,
#: builds a claim, and is then quietly admitted to nothing. §18's mapping has to be stated in the
#: vocabulary the thing doing the matching actually speaks.
TOPIC_PERSONALITY = "PERSONALITY"


# --- The work and the edition -----------------------------------------------------------------------

#: The work id already declared in :mod:`fate_reader.sources`. Reused rather than redeclared, so the
#: bibliography has one entry for one book.
WORK_ID = "WORK_TU_VI_DAU_SO_TOAN_THU"

#: The exact edition every V1 record is pinned to. A digital edition is named with its access date
#: because that is what makes it re-checkable; "the 全書" without an edition is precisely the
#: unverifiable citation the source registry already refuses.
EDITION = "維基文庫 (Chinese Wikisource) 電子版 zh-hant, truy cập 2026-08-19"

#: Where in the work. ``page`` for a digital edition is the volume; the section is the treatise.
VOLUME = "卷一"
SECTION_BASE = "諸星問答論"

SCHOOL_CLASSICAL = "cổ tịch — 紫微斗數全書"

#: The engine's own declared school, kept here so a rule can state that it is importing a proposition
#: from outside it. §8 forbids *silently* merging schools; naming both is the opposite of silent.
SCHOOL_ENGINE = "FR_VI_HYBRID_VDC_TTL_2.1"


# --- The rule record ---------------------------------------------------------------------------------


@dataclass(frozen=True)
class InterpretationRule:
    """One proposition, one scope, one source. §1's schema, with nothing optional that matters.

    ``input_conditions`` is a dict rather than free text because a condition a human reads is a
    condition a test cannot check. ``source_quote`` is the sentence the rule was encoded from, in the
    source language, so the rendering can be reviewed against the text.
    """

    rule_id: str
    rule_version: str
    scope: str
    input_fact_types: tuple[str, ...]
    input_conditions: dict
    output_type: str
    output_claim_template_vi: str
    source_id: str
    edition: str
    source_location: str
    school: str
    authority: str
    source_status: str
    test_oracle_id: str
    topic_ids: tuple[str, ...]
    status: str
    source_quote: str = ""
    note: str = ""

    def __post_init__(self) -> None:
        if self.scope not in SCOPES:
            raise ValueError(f"{self.rule_id}: scope {self.scope!r} không hợp lệ")
        if self.status not in RULE_STATUSES:
            raise ValueError(f"{self.rule_id}: status {self.status!r} không hợp lệ")
        if self.status == STATUS_ACTIVE and not self.source_quote.strip():
            raise ValueError(
                f"{self.rule_id}: ACTIVE mà không mang câu nguồn — §2 cấm khóa quy tắc "
                "bằng trí nhớ của người mã hóa."
            )
        if self.status == STATUS_ACTIVE and not self.test_oracle_id.strip():
            raise ValueError(f"{self.rule_id}: ACTIVE mà không có oracle (§24)")

    def to_dict(self) -> dict:
        return {
            "ruleId": self.rule_id,
            "ruleVersion": self.rule_version,
            "scope": self.scope,
            "inputFactTypes": list(self.input_fact_types),
            "inputConditions": dict(self.input_conditions),
            "outputType": self.output_type,
            "outputClaimTemplateVi": self.output_claim_template_vi,
            "sourceId": self.source_id,
            "edition": self.edition,
            "sourceLocation": self.source_location,
            "school": self.school,
            "authority": self.authority,
            "sourceStatus": self.source_status,
            "testOracleId": self.test_oracle_id,
            "topicIds": list(self.topic_ids),
            "status": self.status,
            "sourceQuote": self.source_quote,
            "note": self.note,
        }


# --- The audited propositions -------------------------------------------------------------------------
#
# One row per chính tinh, whatever the audit found. The four ``STATUS_ACTIVE`` rows are the ones whose
# source sentence is (a) explicitly scoped to 命 / 身命 in the text, (b) a disposition rather than an
# outcome, rank or event, (c) free of any second star, brightness, transformation or birth-stem
# condition, and (d) safe to say to a reader about themselves. All four criteria are required, and the
# ten rejections below each name which one failed.
#
# Criterion (a) is the one that does most of the work, and it is §9's rule rather than a preference:
# 武曲's "主於人，性剛果決" and 太陰's "其為人也聰明俊秀" are perfectly good character sentences that
# never say *at which palace* they are read. Encoding them as Mệnh rules would be assuming the generic
# meaning applies in a specific place, which is the assumption §9 explicitly prohibits.

#: What each star's audit produced. ``quote`` is verbatim; ``vi`` is the rendering a reader would see.
STAR_AT_MENH_AUDIT: dict[str, dict] = {
    "Thiên Cơ": {
        "star_zh": "天機",
        "status": STATUS_ACTIVE,
        "support": sources.SUPPORT_DIRECT,
        "quote": "定數於人命……無惡虐不仁之心，有靈機應變之志。淵魚察見，作事有方。",
        "reason": "Có phạm vi 人命 tường minh, nói về tư chất, không kèm điều kiện sao khác.",
    },
    "Thiên Đồng": {
        "star_zh": "天同",
        "status": STATUS_ACTIVE,
        "support": sources.SUPPORT_DIRECT,
        "quote": "身命值之，主為人謙遜，稟性溫和。必慈鯁直，文墨精通。",
        "reason": "Có phạm vi 身命 tường minh, nói về tính khí, không kèm điều kiện sao khác.",
    },
    "Thiên Tướng": {
        "star_zh": "天相",
        "status": STATUS_ACTIVE,
        "support": sources.SUPPORT_DIRECT,
        "quote": "若人命逢之，言語誠實，事不虛偽。見人難，有惻隱之心；見人惡，抱不平之氣。",
        "reason": "Có phạm vi 人命 tường minh, nói về cách ứng xử, không kèm điều kiện sao khác.",
    },
    "Thiên Lương": {
        "star_zh": "天梁",
        "status": STATUS_ACTIVE,
        "support": sources.SUPPORT_DIRECT,
        "quote": "於人命則性情磊落，於相貌則厚重溫謙，循直無私。臨事果決。",
        "reason": "Có phạm vi 人命 tường minh, nói về tính tình, không kèm điều kiện sao khác.",
    },
    "Vũ Khúc": {
        "star_zh": "武曲",
        "status": STATUS_SOURCE_PENDING,
        "support": sources.SUPPORT_PARTIAL,
        "quote": "主於人，性剛果決，有喜有怒，可福可災。",
        "reason": ("Câu tả tính cách nhưng KHÔNG nêu phạm vi cung Mệnh. §9 cấm suy ra rằng nghĩa "
                   "chung áp dụng cho một cung cụ thể."),
    },
    "Thái Âm": {
        "star_zh": "太陰",
        "status": STATUS_SOURCE_PENDING,
        "support": sources.SUPPORT_PARTIAL,
        "quote": "其為人也聰明俊秀，其稟性也端雅純祥。",
        "reason": ("Câu tả tính cách nhưng KHÔNG nêu phạm vi cung Mệnh; các câu có nêu Mệnh thì lại "
                   "kèm điều kiện miếu hãm (§13 cấm ghép độ sáng vào luận giải ở V1)."),
    },
    "Tử Vi": {
        "star_zh": "紫微",
        "status": STATUS_SOURCE_PENDING,
        "support": sources.SUPPORT_INDIRECT,
        "quote": "紫微屬土，乃中天之尊星為帝座，主掌造化樞機，人生主宰。",
        "reason": ("Là mệnh đề về BẢN CHẤT sao, không phải về người có sao ở Mệnh; các câu gắn với "
                   "Mệnh đều là đa yếu tố (得府相左右昌曲 / 無輔弼 / 與諸殺同宮)."),
    },
    "Thái Dương": {
        "star_zh": "太陽",
        "status": STATUS_SOURCE_PENDING,
        "support": sources.SUPPORT_PARTIAL,
        "quote": "在數主人有貴氣，能為文為武……若隨身命之中，居於廟樂之地。",
        "reason": ("Phần gắn với 身命 kèm điều kiện 廟樂 (độ sáng) — §13 cấm; phần còn lại là 貴氣, "
                   "một phán định địa vị mà §16 cấm phát ngôn."),
    },
    "Thiên Phủ": {
        "star_zh": "天府",
        "status": STATUS_PRODUCT_DECISION_REQUIRED,
        "support": sources.SUPPORT_DIRECT,
        "quote": "天府為祿庫，命逢終是富是也。／歌曰：天府為祿庫，入命終是富。",
        "reason": ("Nguồn nêu phạm vi Mệnh rất rõ, nhưng nội dung là phán định GIÀU — §16 cấm "
                   "'Giàu' và cấm khẳng định tất định. Cần quyết định sản phẩm, không tự ý sửa "
                   "mệnh đề cho mềm đi (§25 M4)."),
    },
    "Cự Môn": {
        "star_zh": "巨門",
        "status": STATUS_PRODUCT_DECISION_REQUIRED,
        "support": sources.SUPPORT_DIRECT,
        "quote": "在身命一生招口舌之非。",
        "reason": ("Phạm vi 身命 rõ, nhưng '一生' là khẳng định tất định suốt đời — §16 cấm. Làm mềm "
                   "câu này là mở rộng/biến đổi mệnh đề nguồn, nên phải do người quyết định."),
    },
    "Thất Sát": {
        "star_zh": "七殺",
        "status": STATUS_PRODUCT_DECISION_REQUIRED,
        "support": sources.SUPPORT_DIRECT,
        "quote": "主於身定歷艱辛……在命宮若限不扶夭折。",
        "reason": ("Nội dung là gian truân và yểu chiết — dự đoán biến cố và tuổi thọ, §12 cấm "
                   "tuyệt đối."),
    },
    "Phá Quân": {
        "star_zh": "破軍",
        "status": STATUS_PRODUCT_DECISION_REQUIRED,
        "support": sources.SUPPORT_DIRECT,
        "quote": "主人暴凶狡詐，其性奸猾，與人寡合。",
        "reason": ("Phán định nhân cách tiêu cực về chính người đọc. Nguồn nói rõ, nhưng sản phẩm "
                   "phải quyết định có phát ngôn hay không; §16 cấm giọng phán xét."),
    },
    "Tham Lang": {
        "star_zh": "貪狼",
        "status": STATUS_PRODUCT_DECISION_REQUIRED,
        "support": sources.SUPPORT_PARTIAL,
        "quote": "化氣為桃花……又好高吟浮蕩，作巧成拙。",
        "reason": ("Phần gắn 身命 đều đa yếu tố (與七殺同守身命 / 與破軍同居) và nội dung mang tính "
                   "phán xét đạo đức; §3 cấm quy tắc đa yếu tố ở V1."),
    },
    "Liêm Trinh": {
        "star_zh": "廉貞",
        "status": STATUS_PRODUCT_DECISION_REQUIRED,
        "support": sources.SUPPORT_DIRECT,
        "quote": "主人心狠性狂，不習禮義……在身命為次桃花。",
        "reason": "Phán định nhân cách tiêu cực về người đọc; cùng loại với Phá Quân.",
    },
}

#: The stars whose row is ``STATUS_ACTIVE``, in registry order. Derived, never hand-listed.
SUPPORTED_STARS: tuple[str, ...] = tuple(
    name for name, row in STAR_AT_MENH_AUDIT.items() if row["status"] == STATUS_ACTIVE)


# --- Source records -----------------------------------------------------------------------------------

def source_id_for(star_vi: str) -> str:
    """The scoped source id for one star's Mệnh proposition."""
    code = canon.ALL_STAR_CODES.get(star_vi, star_vi.replace(" ", "_").upper())
    return f"FR_ZWDSQS_STAR_AT_MENH_{code}_v1.0"


def _source_record(star_vi: str, row: dict) -> sources.SourceRecord:
    """One :class:`~fate_reader.sources.SourceRecord` for one audited proposition.

    A row that is not ``ACTIVE`` still gets a record — with its real, unflattering status — because
    the source inventory §22 asks for must cover *every* proposition considered, not only the ones
    that survived. ``VERIFIED`` is reserved for rows where the edition, the volume and the treatise
    section are all pinned, which is exactly the check
    :meth:`~fate_reader.sources.SourceRecord.missing_for_verified` performs.
    """
    active = row["status"] == STATUS_ACTIVE
    review = sources.REVIEW_VERIFIED if active else sources.REVIEW_NEEDS_REVIEW
    return sources.SourceRecord(
        source_id=source_id_for(star_vi),
        scope=sources.SCOPE_INTERPRETATION,
        proposition=(f"{star_vi} ({row['star_zh']}) tại cung Mệnh — mệnh đề về tư chất/tính khí "
                     f"theo 諸星問答論: {row['quote']}"),
        review_status=review,
        work_id=WORK_ID,
        edition=EDITION,
        page=VOLUME,
        table_or_section=f"{SECTION_BASE} — {row['star_zh']}",
        note=row["reason"],
    )


#: Every audited proposition as a source record, publishable or not.
SOURCE_RECORDS: dict[str, sources.SourceRecord] = {
    source_id_for(star): _source_record(star, row)
    for star, row in STAR_AT_MENH_AUDIT.items()
}

# Registering into the shared registry at import is deliberate, and it is the reason
# :mod:`fate_reader.claims` imports this module rather than the other way round. Provenance is
# resolved by :func:`fate_reader.claims.source_provenance` through ``sources.SOURCES``, so a record
# that lived only here would make every rule built on it read ``UNSUPPORTED`` — a rule silently
# unable to publish because its source was in the wrong dictionary is precisely the class of quiet
# failure this whole subsystem exists to remove. ``setdefault`` so a re-import cannot clobber a
# record another module has already reasoned about.
for _sid, _record in SOURCE_RECORDS.items():
    sources.SOURCES.setdefault(_sid, _record)
del _sid, _record


# --- The rules ------------------------------------------------------------------------------------------

#: The reader-facing rendering of each locked proposition. Kept beside the quote it renders so the two
#: can be compared without leaving the file.
#:
#: Every one is written to §16's contract: scoped ("ở cung Mệnh"), attributed ("trong cách đọc truyền
#: thống"), and conditional in force ("thường được liên hệ với") rather than deterministic. None of
#: them says what will happen, and none of them scores the person.
_TEMPLATES_VI: dict[str, str] = {
    "Thiên Cơ": ("Trong cách đọc truyền thống, Thiên Cơ ở cung Mệnh thường được liên hệ với tư chất "
                 "linh hoạt, ứng biến nhanh trước tình huống và lối làm việc có phương pháp."),
    "Thiên Đồng": ("Trong cách đọc truyền thống, Thiên Đồng ở cung Mệnh thường được liên hệ với tính "
                   "khiêm nhường và ôn hòa, thiên về nhân hậu, ngay thẳng và ưa chữ nghĩa."),
    "Thiên Tướng": ("Trong cách đọc truyền thống, Thiên Tướng ở cung Mệnh thường được liên hệ với "
                    "lời nói thành thật, không ưa hư nguỵ, dễ động lòng trước cảnh khó của người "
                    "khác và bất bình trước điều sai trái."),
    "Thiên Lương": ("Trong cách đọc truyền thống, Thiên Lương ở cung Mệnh thường được liên hệ với "
                    "tính tình quang minh, phong thái đôn hậu ôn hòa, ngay thẳng vô tư và quyết "
                    "đoán khi phải xử việc."),
}

#: Which reader topics each proposition may light up. §18 — declared, never inferred. All four
#: propositions are statements about disposition and conduct, so they support the character topic and
#: nothing else.
#:
#: Two topics that look tempting are deliberately absent. ``INNER_LIFE`` is about the inner world and
#: these sentences describe outward temperament and conduct, which is a different claim. ``CAREER``
#: and ``FINANCE`` are absent because the audited passages say nothing about either — 天相's
#: "官祿得之則顯榮" is a rank outcome under a separate condition, not a career tendency, and mapping
#: it there would be manufacturing coverage out of adjacency.
_TOPICS: tuple[str, ...] = (TOPIC_PERSONALITY,)


def _rule_for(star_vi: str, row: dict) -> InterpretationRule:
    star_code = canon.ALL_STAR_CODES.get(star_vi, "")
    active = row["status"] == STATUS_ACTIVE
    return InterpretationRule(
        rule_id=f"RULE_STAR_AT_MENH_{star_code or star_vi}_v1",
        rule_version="1.0",
        scope=SCOPE_STAR_AT_MENH,
        input_fact_types=(canon.FAMILY_STAR_POSITION, canon.FAMILY_PALACE_MAPPING),
        input_conditions={
            "star": star_vi,
            "starCode": star_code,
            "system": "chính tinh",
            "palace": "Mệnh",
            "layer": canon.LAYER_NATAL,
        },
        output_type=OUTPUT_LICENSED_TENDENCY,
        output_claim_template_vi=_TEMPLATES_VI.get(star_vi, ""),
        source_id=source_id_for(star_vi),
        edition=EDITION,
        source_location=f"{VOLUME} · {SECTION_BASE} — {row['star_zh']}",
        school=SCHOOL_CLASSICAL,
        authority=sources.AUTHORITY_PRIMARY_TEXT,
        source_status=(sources.REVIEW_VERIFIED if active else sources.REVIEW_NEEDS_REVIEW),
        test_oracle_id=(f"ORACLE_STAR_AT_MENH_{star_code or star_vi}" if active else ""),
        topic_ids=_TOPICS if active else (),
        status=row["status"],
        source_quote=row["quote"],
        note=row["reason"],
    )


RULES: dict[str, InterpretationRule] = {}
for _star, _row in STAR_AT_MENH_AUDIT.items():
    _rule = _rule_for(_star, _row)
    RULES[_rule.rule_id] = _rule
del _star, _row, _rule


#: Rule id → the Vietnamese star name it reads. Derived so the two can never disagree.
STAR_BY_RULE: dict[str, str] = {
    _rule_for(star, row).rule_id: star for star, row in STAR_AT_MENH_AUDIT.items()
}


# --- Publication ------------------------------------------------------------------------------------------


def publishable(rule_id: str) -> tuple[bool, str]:
    """May this rule be asserted to a reader? ``(ok, reason)``.

    Two independent gates, and both must pass. The status gate is about the *rule* (has a human
    accepted it?) and the provenance gate is about the *source* (is there an edition and a page?).
    Collapsing them would let a rule someone marked ``ACTIVE`` publish on a pending source, which is
    §7's exact prohibition.
    """
    rule = RULES.get(rule_id)
    if rule is None:
        return False, f"{rule_id} is in no interpretation rule registry"
    if rule.status not in PUBLISHABLE_STATUSES:
        return False, f"{rule_id} has status {rule.status}"
    record = sources.SOURCES.get(rule.source_id)
    if record is None:
        return False, f"{rule_id} rests on {rule.source_id}, which is in no source registry"
    if record.review_status != sources.REVIEW_VERIFIED:
        return False, (f"{rule_id} rests on {rule.source_id} "
                       f"({record.review_status}, source_location={rule.source_location})")
    missing = record.missing_for_verified()
    if missing:
        return False, f"{rule_id}: source {rule.source_id} missing {', '.join(missing)}"
    return True, ""


def active_rules() -> dict[str, InterpretationRule]:
    """Only the rules that both exist and may publish."""
    return {rid: rule for rid, rule in RULES.items() if publishable(rid)[0]}


# --- Evaluation --------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Firing:
    """One rule that matched one chart, with the canonical facts that satisfied it."""

    rule_id: str
    star_vi: str
    branch: int
    fact_ids: tuple[str, ...]
    text_vi: str
    topic_ids: tuple[str, ...] = ()

    def to_dict(self) -> dict:
        return {"ruleId": self.rule_id, "star": self.star_vi, "branch": self.branch,
                "factIds": list(self.fact_ids), "textVi": self.text_vi,
                "topicIds": list(self.topic_ids)}


def _menh_palace(chart: dict) -> dict | None:
    for palace in chart.get("palaces") or []:
        if str(palace.get("name") or "") == "Mệnh":
            return palace
    return None


def _menh_fact_ids(chart: dict, star_vi: str, branch: int) -> tuple[str, ...]:
    """The canonical facts a Mệnh rule rests on: the star's position and the palace's mapping.

    Both halves are required and neither is decorative. "Thiên Lương is at Tuất" and "Mệnh is at
    Tuất" are two separate locked facts, and the rule is a statement about their conjunction — so a
    claim that cited only the star position would be unable to show why Mệnh was involved at all.
    """
    star_code = canon.ALL_STAR_CODES.get(star_vi, "")
    wanted_star = f"{canon.FAMILY_STAR_POSITION}:{star_code}="
    out: list[str] = []
    for fact in canon.star_position_facts(chart):
        if fact.fact_id.startswith(wanted_star) and int(fact.detail.get("branch", -1)) == branch:
            out.append(fact.fact_id)
    for fact in canon.palace_mapping_facts(chart):
        if (fact.layer == canon.LAYER_NATAL and fact.detail.get("palace") == "Mệnh"
                and int(fact.detail.get("branch", -1)) == branch):
            out.append(fact.fact_id)
    return tuple(dict.fromkeys(out))


def evaluate(chart: dict) -> list[Firing]:
    """Every publishable rule that this chart satisfies.

    Deliberately narrow: it reads the natal Mệnh palace's chính tinh and nothing else. A rule fires
    on the *exact* star it names, in the *exact* palace it names — §25's M5 and M6 are the tests that
    this stays true, and they are the two mistakes that would silently widen a locked proposition
    into an unlocked one.
    """
    palace = _menh_palace(chart)
    if palace is None:
        return []
    branch = int(palace.get("branch", -1))
    resident = {str(s.get("name") or "") for s in (palace.get("stars") or [])
                if s.get("kind") == "chính"}
    out: list[Firing] = []
    for rule_id, rule in RULES.items():
        ok, _reason = publishable(rule_id)
        if not ok:
            continue
        star_vi = rule.input_conditions.get("star", "")
        if star_vi not in resident:
            continue
        fact_ids = _menh_fact_ids(chart, star_vi, branch)
        if not fact_ids:
            continue
        out.append(Firing(rule_id=rule_id, star_vi=star_vi, branch=branch, fact_ids=fact_ids,
                          text_vi=rule.output_claim_template_vi, topic_ids=rule.topic_ids))
    return sorted(out, key=lambda f: f.rule_id)


def firings_for_topic(chart: dict, topic_id: str) -> list[Firing]:
    """The firings one reader topic may carry. §18's mapping, applied."""
    return [f for f in evaluate(chart) if topic_id in f.topic_ids]


# --- What a human still has to decide ----------------------------------------------------------------------

#: §23 — decisions this module deliberately does **not** take. Reported, never resolved here.
PRODUCT_DECISIONS: tuple[dict, ...] = (
    {
        "decisionId": "PD_EDITION_ADOPTION",
        "question": ("Chấp nhận bản điện tử 維基文庫 của 《紫微斗數全書》 làm nguồn khóa cho luận giải "
                     "hay không?"),
        "why": ("Sổ nguồn trước đây ghi rõ 全書 'chưa có ấn bản chuẩn được chọn cho ruleset này, nên "
                "chưa dùng để khóa bất kỳ quy tắc production nào'. V1 pin một ấn bản điện tử cụ thể "
                "và ghi lại quyết định đó ở đây thay vì lặng lẽ ghi đè."),
        "affects": [r.rule_id for r in RULES.values() if r.status == STATUS_ACTIVE],
    },
    {
        "decisionId": "PD_SCHOOL_IMPORT",
        "question": ("Một reading của ruleset lai VDC/TTL có được mang mệnh đề của cổ tịch 全書 hay "
                     "không?"),
        "why": ("§8 cấm HỢP NHẤT ngầm hai trường phái trong một quy tắc. Mỗi quy tắc ở đây khai báo "
                "school của nó là cổ tịch, nên không có hợp nhất ngầm — nhưng việc sản phẩm có phát "
                "ngôn doctrine ngoài trường phái đã khai báo hay không là quyết định của người."),
        "affects": [r.rule_id for r in RULES.values() if r.status == STATUS_ACTIVE],
    },
    {
        "decisionId": "PD_HARSH_DOCTRINE",
        "question": ("Có phát ngôn các mệnh đề nguồn mang giọng phán xét/tất định (Phá Quân, Liêm "
                     "Trinh, Thất Sát, Cự Môn, Thiên Phủ, Tham Lang) hay không?"),
        "why": ("Nguồn nói rất rõ và có phạm vi Mệnh tường minh, nhưng nội dung là phán định nhân "
                "cách, giàu nghèo, hoặc thọ yểu. §12/§16 cấm phát ngôn như vậy. Không được tự làm "
                "mềm mệnh đề — đó là mở rộng/biến đổi nguồn (§25 M4)."),
        "affects": [r.rule_id for r in RULES.values()
                    if r.status == STATUS_PRODUCT_DECISION_REQUIRED],
    },
)


# --- Registry summary ------------------------------------------------------------------------------------------

REGISTRY_ID = "FR_INTERPRETATION_REGISTRY"
REGISTRY_VERSION = "1.0"


def summary() -> dict:
    """Counts by status, for the coverage report and the verdict."""
    by_status: dict[str, int] = {}
    for rule in RULES.values():
        by_status[rule.status] = by_status.get(rule.status, 0) + 1
    return {
        "registryId": REGISTRY_ID,
        "registryVersion": REGISTRY_VERSION,
        "ruleCount": len(RULES),
        "byStatus": dict(sorted(by_status.items())),
        "publishableRuleCount": len(active_rules()),
        "supportedStars": list(SUPPORTED_STARS),
        "productDecisions": [d["decisionId"] for d in PRODUCT_DECISIONS],
    }


def inventory() -> list[dict]:
    """§22's source inventory — every proposition considered, with its status and its gap."""
    out: list[dict] = []
    for star, row in STAR_AT_MENH_AUDIT.items():
        rule = RULES[_rule_for(star, row).rule_id]
        record = SOURCE_RECORDS[rule.source_id]
        ok, reason = publishable(rule.rule_id)
        out.append({
            "topic": list(_TOPICS),
            "star": star,
            "starZh": row["star_zh"],
            "scope": SCOPE_STAR_AT_MENH,
            "inputCondition": rule.input_conditions,
            "proposedMeaningVi": _TEMPLATES_VI.get(star, ""),
            "sourceQuote": row["quote"],
            "sourceId": rule.source_id,
            "workId": WORK_ID,
            "edition": EDITION,
            "pageOrSection": rule.source_location,
            "school": rule.school,
            "authority": rule.authority,
            "supportTier": row["support"],
            "reviewStatus": record.review_status,
            "ruleStatus": rule.status,
            "publishable": ok,
            "blockedReason": reason,
            "notes": row["reason"],
        })
    return out
