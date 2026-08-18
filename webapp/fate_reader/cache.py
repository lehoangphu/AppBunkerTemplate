"""Server-side cache and background pre-generation for Fate Reader's AI readings.

The chart maths is instant, but every *reading* (aspect summaries, đại vận overview, the two on-demand
"detail" panels, and both halves of a chart comparison) is a luna call that takes 2–6s each — and the
đại vận detail, at up to 6000 tokens, is the heaviest. Tapping "view more" therefore felt slow. This
module removes that wait two ways:

1. **Cache.** Every reading is stored keyed by ``(kind, index, lang, chart signature)`` — in a small
   in-process LRU for speed, and in the ``fate_reader_readings`` table so it survives a restart and is
   shared across the workers/threads of the one process. A reading is generated once and thereafter
   returned instantly, in either language. A comparison folds the *second* chart into the index (see
   :func:`_pair`), so a pair is keyed by both charts.

2. **Warm ahead.** When the reader loads the đại vận overview (or the aspect summaries, or a chart
   comparison), we kick off background generation of every eligible period's detail (or every aspect's
   deep reading, or the comparison's deep reading) concurrently through a small bounded pool, so by the
   time they tap it is already cached. Saving a chart warms it too, so re-opening a saved chart is
   immediate.

Everything degrades exactly like the rest of the app: :func:`db.get_engine` raises ``RuntimeError``
when no database is configured, connectivity failures surface as ``SQLAlchemyError``/``OSError``, and
:data:`CACHE_ERRORS` gathers all three so a missing or unreachable database silently falls back to the
in-memory cache (and, failing that, to generating on demand). The cache is never load-bearing: a miss
just costs the original luna call.
"""

from __future__ import annotations

import hashlib
import json
import logging
import threading
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from sqlalchemy import (
    Column,
    DateTime,
    MetaData,
    String,
    Table,
    Text,
    delete,
    insert,
    inspect,
    select,
)
from sqlalchemy.exc import SQLAlchemyError

import db

from . import llm

_log = logging.getLogger(__name__)

# The same "database is unavailable" tuple the rest of the app uses. RuntimeError matters because
# db.get_engine() raises it when no connection string is configured, so a narrow except would turn a
# missing database into a crash in a background warm thread instead of a clean no-op.
CACHE_ERRORS = (SQLAlchemyError, OSError, RuntimeError)

TABLE_PREFIX = "fate_reader_"

metadata = MetaData()

# One row per generated reading. The payload is JSON ``{"v": <reading>}`` so a reading that is a dict
# (the aspect summaries) and one that is a string (the details/overview) share one column and one code
# path. Keyed by a content hash of everything the model saw, so an identical chart in the same
# language reuses the same reading.
readings = Table(
    f"{TABLE_PREFIX}readings",
    metadata,
    Column("cache_key", String(64), primary_key=True),
    Column("content", Text, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, index=True),
)

# In-process LRU. Bounds memory (each reading is a few KB) while keeping the hot set instant even when
# the database is down or slow. Guarded by its own lock; independent of the DB layer.
_MEM_MAX = 1024
_mem: "OrderedDict[str, str]" = OrderedDict()
_mem_lock = threading.Lock()

# Per-key generation locks. When a warm task and a user tap race on the same key, the second waits on
# the first and gets the cached result — so luna is called at most once per (chart, kind, index,
# lang), never twice.
_inflight_lock = threading.Lock()
_inflight: "dict[str, threading.Lock]" = {}

# A small, shared, bounded pool for background warming. Deliberately tiny: luna shares one Azure key
# with realtime/FLUX and has real rate limits, so we cap concurrency rather than fan out one thread
# per period per user. Warm tasks that hit an already-cached key return almost immediately, so the
# queue drains fast.
_WARM_WORKERS = 3
_executor = ThreadPoolExecutor(max_workers=_WARM_WORKERS, thread_name_prefix="fr-warm")

# --- who goes first ----------------------------------------------------------
#
# Warming is a *nice to have* competing with a reader who is waiting. Loading the summaries fires 11
# background detail generations, and the đại vận panel another 8, all against one luna deployment
# with a real rate limit — so the reader's own next request queued behind nineteen speculative ones
# and came back 429, which the page could only report as a connection error. The pool bounds how
# many run at once; this bounds *when* they run. A warm task waits while any foreground reading is
# in flight, so the work the reader is actually looking at always goes first, and warming fills the
# gaps between requests instead of racing them.
#
# The wait is bounded: a foreground request that never finishes must not park warming forever, and
# a warm task holding a pool thread while it waits is exactly the intent — it is how the queue stays
# behind the reader rather than beside them.
_WARM_YIELD_SECONDS = 25
_foreground_lock = threading.Lock()
_foreground = 0
_foreground_idle = threading.Event()
_foreground_idle.set()


class _Foreground:
    """Context manager marking a reading the reader is waiting for, so warming stands aside.

    Deliberately deadlock-free: a warm task waits on the idle event *before* it touches a key lock,
    and a foreground call never waits on the event at all — so the only thing a foreground request
    can ever wait for is a key lock held by a warm task already generating the very reading it
    wants, which is the outcome the cache exists to produce.
    """

    def __enter__(self):
        global _foreground
        with _foreground_lock:
            _foreground += 1
            _foreground_idle.clear()
        return self

    def __exit__(self, *exc):
        global _foreground
        with _foreground_lock:
            _foreground -= 1
            if _foreground <= 0:
                _foreground = 0
                _foreground_idle.set()
        return False


def foreground() -> _Foreground:
    """Mark the enclosing block as work a reader is waiting for (see :class:`_Foreground`)."""
    return _Foreground()

_schema_lock = threading.Lock()
_schema_ready = False


# --- schema (lazy, degrading) ------------------------------------------------


def _ensure_schema() -> bool:
    """Create the readings table on first use; return False if the database is unavailable.

    Lazy and tolerant of a concurrent creator exactly like ``schema.ensure_schema`` — but it never
    raises, because a warm task runs off the request thread and a caching failure must only cost the
    cache, never the app.
    """
    global _schema_ready
    if _schema_ready:
        return True
    with _schema_lock:
        if _schema_ready:
            return True
        try:
            engine = db.get_engine()
            try:
                metadata.create_all(engine, checkfirst=True)
            except SQLAlchemyError:
                if readings.name not in set(inspect(engine).get_table_names()):
                    raise
            _schema_ready = True
            return True
        except CACHE_ERRORS:
            return False


# --- key + memory layer ------------------------------------------------------

# Bump a kind's version when the facts or the prompt behind that kind of reading change, so a reading
# written under the old wording is not served forever afterwards. The chart brief is part of the key,
# but the prompts and the persona are not — when the boundary period stopped being truncated at age
# 80, every stored đại vận reading still said "đến 80 tuổi", and when the persona stopped claiming
# that no two periods share a tứ hóa set, every stored reading still read the repeats as four
# separate phases. Kinds absent from this map are version 1.
#
# v16/v15 (v4 for dai_van_part, v11 for the compare kinds): the rule-layer redesign,
# FR_VI_HYBRID_VDC_TTL_2.1. The brief now carries a locked canonical fact table (star positions,
# flanked branches, per-layer palace names and branch relations as codes), every synthesis record
# carries the licence that decided whether its facts could be joined, and the persona forbids the
# model from naming a relation, choosing an affected palace or merging two facts. The brief is part
# of the cache key so most stored readings would rotate anyway — the persona is not, and a reading
# written under the old one asserts relations the engine never authorised, so the bump makes the
# regeneration total rather than incidental.
#
# v15/v14: the render gate. Every stored reading was written and post-processed before any structural
# check existed, so any of them can be carrying the four broken shapes a reviewer found — a block
# concluding with no premise, a "nhưng" with nothing before it, a heading whose subject never
# arrives, a "cả bốn" whose defining sentence was deleted. Three of the four are caused by *later*
# passes eating a premise, which means the stored text is broken on disk rather than merely
# generated from a weaker prompt: it cannot be fixed by anything except regenerating it.
#
# v14/v13: the strength ruleset, BAZI_STRENGTH_CANONICAL_v1.0. Every stored reading was written while
# the engine reached the words "Tỷ Kiếp vượng … Tài nhược" by comparing two *counts*
# (``peers >= wealth * 2``), with no nguyệt lệnh, no thông căn and nothing to trace. Those readings
# argued from an adjective the pipeline never proved, and on some charts the rule now declines to make
# the claim at all — a conclusion that disappears, not one that shifts. The brief carries the new
# TRẠNG THÁI MẠNH YẾU block on every chart, so the keys would rotate anyway; the bump makes it total
# and explicit.
#
# v13/v12: the readability pass. A reader reviewing a whole shipped profile found three defects in
# the prose itself: one warning repeated more than fifteen times (every section was handed the
# chart's reading locks as mandatory content — they are now scoped, see ``tuvi._reading_locks``), the
# pronoun drifting between "bạn", "chị", "bà" and "người này" inside a single section, and internal
# ids leaking into the text, one of them mistyped. Every stored reading was written before the
# scoping, the address rule, the jargon-gloss rule and the per-period paragraphing existed, and the
# repetition is the defect a reader notices first, so every kind rotates.
#
# v12/v11 (and one more for every other kind): the layered-palace audit. The brief now hands over
# pre-rendered palace tokens and the section's focus layer, and prose may no longer name a palace
# bare or fuse it with a layer ("Mệnh vận"). Every stored reading was written before that grammar
# existed, and a stored sentence with an unlabelled palace is exactly the ambiguity the audit
# removed, so every kind rotates again.
#
# v11/v10 (and v10/v9 for the rest): the ruleset refactor, FR_VI_HYBRID_VDC_TTL_2.0. Every stored
# reading was written under a prompt that let the model combine độ sáng, tứ hóa and Tuần/Triệt into
# conclusions with no rule behind them — automatic "Khoa giải Kỵ", "chiết Lộc — được rồi lại mất",
# Tuần/Triệt meaning only "slow", a Cự Môn Hóa Kỵ turned into a career, and a hóa named with the
# palace of the wrong layer. Those sentences are wrong in a way no later chart change would clear, and
# the new brief carries the synthesis records that replace them, so every kind rotates.
#
# v10/v9: the Bát Tự đại vận were being read off the Tử Vi palace stem. Every stored reading that
# touched a decade weighed a Ngũ Hổ Độn palace stem against the nhật chủ — a different quantity from
# a different source — and the genuine luck pillars (a full can-chi run from the month pillar, on
# solar-term ages) were absent, so the Tài/Quan stretch a reader most wants was left blank. The
# conclusions flip rather than shift, so every stored reading of every chart must be regenerated.
#
# v9/v8: the độ sáng table was pinned to one source (VI_THAI_THU_LANG_v1.0) and three cells that had
# leaked in from the Trung Châu column were corrected — Thái Dương at Sửu (Hãm → Đắc), Thái Âm at Sửu
# (Miếu → Đắc) and Thái Âm at Tý (Miếu → Vượng). A grade is load-bearing: every stored reading of a
# chart with the Sun or the Moon on those branches argued from the wrong brightness, and the sentences
# it produced are wrong in a way no later chart change would ever clear. The ruleset note in the chart
# brief changed too, so most keys would rotate anyway — this bump makes the regeneration total and
# explicit rather than incidental.
#
# v8/v7: the thập thần layer. Every reading written before it interpreted the raw element counts as a
# status table — "Thủy 0" became "you have no groundwater to recover with" — so every stored reading
# carries that error and must not be served again.
_KIND_VERSION = {
    "dai_van": 15,
    "dai_van_part": 3,
    "dai_van_detail": 14,
    "aspects": 14,
    "aspect_group": 14,
    "aspect_detail": 14,
    "compare": 10,
    "compare_detail": 10,
}


def _key(kind: str, lang: str, index, chart: dict) -> str:
    """A stable content hash of everything that determines the reading.

    The signature is the chart *brief* the model actually reads — so any two charts that present the
    model with the same facts (and the same kind/index/language) correctly share a cached reading —
    plus the kind, its version, the period/aspect index and the language.

    **And the report build identity** (Phase 3C §19). The brief alone was not enough, and the gap was
    not theoretical: a reading cached before a doctrine edit, a registry version, a pattern
    reclassification or a narrative-policy change was served unchanged afterwards, because none of
    those things appear in the text the model is shown. ``report_build_id`` folds the semantic
    snapshot, the source-evidence state and the composition versions into one value, so an entry
    written under one build is **unreachable** under the next rather than merely unlikely to be hit.

    **And the authoritative pipeline** (§12). ``report_build_id`` is the identity of a report
    *implementation*, and both pipelines can share one — so without this a reading generated while
    ``NEW_FRAMEWORK_V1`` was authoritative could be served verbatim after a rollback to
    ``OLD_REPORT``, and the operator's rollback would appear to have done nothing. The token is empty
    for ``OLD``, which keeps every entry already cached under the old pipeline reachable: shipping
    the routing wiring must not itself cost a cache flush, and the separation is complete either way
    because ``NEW`` writes under a key ``OLD`` cannot form.

    Degrading to the old key when the identity cannot be computed is deliberate: a cache is an
    optimisation, and it must not be able to cost a reader their reading. The consequence of the
    fallback is a stale entry, which is exactly the pre-3C behaviour and no worse.
    """
    brief = llm._chart_brief(chart)  # noqa: SLF001 — the brief is the model's exact input.
    version = _KIND_VERSION.get(kind, 1)
    try:
        from . import snapshot as unified  # noqa: PLC0415 — avoids an import cycle at module load

        build = unified.report_build_id(chart)
    except Exception:  # noqa: BLE001 — never let identity break a cache lookup
        _log.exception("fate_reader: cache key could not read report_build_id")
        build = ""
    try:
        from . import authority  # noqa: PLC0415 — avoids an import cycle at module load

        pipeline = authority.pipeline_cache_token()
    except Exception:  # noqa: BLE001 — same rule: identity must never break a lookup
        _log.exception("fate_reader: cache key could not read the authoritative pipeline")
        pipeline = ""
    raw = (f"{kind}.v{version}\x1f{llm._norm_lang(lang)}\x1f{index}\x1f{build}"  # noqa: SLF001
           f"{pipeline}\x1f{brief}")
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _pair(other_chart: dict) -> str:
    """The cache *index* identifying the second chart of a comparison.

    A comparison reading is about **two** charts, but :func:`_key` only hashes one, so the other
    chart is folded into the index: a short hash of its own brief. Two comparisons that show the
    model the same pair therefore share a reading, and swapping the other person changes the key.
    Order matters and is preserved — chart A read against B is not the reading B gets against A.
    """
    return hashlib.sha256(llm._chart_brief(other_chart).encode("utf-8")).hexdigest()[:32]  # noqa: SLF001


def _mem_get(key: str) -> str | None:
    with _mem_lock:
        val = _mem.get(key)
        if val is not None:
            _mem.move_to_end(key)
        return val


def _mem_put(key: str, payload: str) -> None:
    with _mem_lock:
        _mem[key] = payload
        _mem.move_to_end(key)
        while len(_mem) > _MEM_MAX:
            _mem.popitem(last=False)


def _key_lock(key: str) -> threading.Lock:
    with _inflight_lock:
        lock = _inflight.get(key)
        if lock is None:
            lock = threading.Lock()
            _inflight[key] = lock
        return lock


# --- database layer (all silently degrading) ---------------------------------


def _db_get(key: str) -> str | None:
    if not db.is_configured() or not _ensure_schema():
        return None
    try:
        with db.get_engine().connect() as conn:
            row = conn.execute(
                select(readings.c.content).where(readings.c.cache_key == key)
            ).first()
        return row[0] if row else None
    except CACHE_ERRORS:
        return None


def _db_put(key: str, payload: str) -> None:
    if not db.is_configured() or not _ensure_schema():
        return
    try:
        with db.get_engine().begin() as conn:
            exists = conn.execute(
                select(readings.c.cache_key).where(readings.c.cache_key == key)
            ).first()
            if exists:
                return
            conn.execute(
                insert(readings).values(
                    cache_key=key,
                    content=payload,
                    created_at=datetime.now(timezone.utc),
                )
            )
    except CACHE_ERRORS:
        # Includes the IntegrityError of a concurrent writer inserting the same key — a harmless race,
        # since both wrote the same content.
        return


def _db_delete(key: str) -> None:
    if not db.is_configured() or not _ensure_schema():
        return
    try:
        with db.get_engine().begin() as conn:
            conn.execute(delete(readings).where(readings.c.cache_key == key))
    except CACHE_ERRORS:
        return


# --- public API --------------------------------------------------------------


def reading(kind: str, lang: str, index, chart: dict, produce):
    """Return a cached reading, or generate it with ``produce`` and cache it.

    ``produce`` is a zero-arg callable returning the reading (a str or a dict). It is called at most
    once per key even under concurrent access, and any :class:`llm.LLMError` it raises propagates
    unchanged (and is *not* cached), so a transient luna failure is retried next time rather than
    remembered.
    """
    try:
        key = _key(kind, lang, index, chart)
    except (KeyError, TypeError, ValueError):
        # A malformed chart can't be keyed; let produce() run (and raise the real validation error).
        return produce()

    payload = _mem_get(key)
    if payload is None:
        payload = _db_get(key)
        if payload is not None:
            _mem_put(key, payload)
    if payload is not None:
        try:
            return json.loads(payload)["v"]
        except (ValueError, KeyError, TypeError):
            pass  # Corrupt cache entry — regenerate below.

    lock = _key_lock(key)
    with lock:
        # Re-check inside the lock: a racing caller may have produced it while we waited.
        payload = _mem_get(key)
        if payload is None:
            payload = _db_get(key)
        if payload is not None:
            _mem_put(key, payload)
            try:
                return json.loads(payload)["v"]
            except (ValueError, KeyError, TypeError):
                pass

        value = produce()
        payload = json.dumps({"v": value}, ensure_ascii=False)
        _mem_put(key, payload)
        _db_put(key, payload)
        return value


def peek(kind: str, lang: str, index, chart: dict):
    """Return a cached reading if one exists, else ``None``. Never generates, never raises.

    The grouped summary route uses it to answer from a whole-panel ``aspects`` reading that an
    earlier batch call (or a warm) already produced — so switching a reader onto the progressive
    path never re-asks the model for text the cache is already holding.
    """
    try:
        key = _key(kind, lang, index, chart)
    except (KeyError, TypeError, ValueError):
        return None
    payload = _mem_get(key)
    if payload is None:
        payload = _db_get(key)
        if payload is not None:
            _mem_put(key, payload)
    if payload is None:
        return None
    try:
        return json.loads(payload)["v"]
    except (ValueError, KeyError, TypeError):
        return None


def compare_reading(kind: str, lang: str, chart: dict, other_chart: dict, produce):
    """Return a cached **comparison** reading of ``chart`` against ``other_chart``.

    The compare narratives cost the same 2–6s luna call as every other reading and were the last
    ones generated from scratch on every view, so re-opening a comparison the reader had already
    read made them wait again for text they had seen. Keyed by both charts (via :func:`_pair`) plus
    the kind and language, exactly like the rest, and degrading the same way: an unkeyable chart
    just generates on demand.
    """
    try:
        index = _pair(other_chart)
    except (KeyError, TypeError, ValueError):
        return produce()
    return reading(kind, lang, index, chart, produce)


def _warm_one(kind: str, lang: str, index, chart: dict, produce) -> None:
    """Generate and cache one reading in the background, swallowing every failure.

    A warm is best-effort: luna can 502 or time out for one period without the panel caring, and the
    reader will simply generate that one on tap. We log so a rising failure rate is visible.

    It stands aside first (see :func:`foreground`): a reader waiting on a summary must never queue
    behind a speculative one.
    """
    try:
        _foreground_idle.wait(timeout=_WARM_YIELD_SECONDS)
        reading(kind, lang, index, chart, produce)
    except llm.LLMError:
        _log.warning("fate_reader warm miss kind=%s index=%s lang=%s", kind, index, lang)
    except Exception:  # noqa: BLE001 — a warm thread must never take the process down.
        _log.exception("fate_reader warm crashed kind=%s index=%s", kind, index)


# --- invalidation: "generate this again" -------------------------------------
#
# The cache key is a hash of what the model was shown, so a *changed* chart already produces a new
# reading by itself. What it cannot notice is the reading going stale for a reason outside the chart
# — a prompt or model change, or simply a poor answer the reader wants re-rolled. Dropping the key is
# what turns the next request back into a real luna call, and it is deliberately the whole mechanism:
# `reading()` stays untouched, so the hot path has no refresh branch to get wrong.


def invalidate(kind: str, lang: str, index, chart: dict) -> None:
    """Forget one reading, so the next request regenerates it. Never raises."""
    try:
        key = _key(kind, lang, index, chart)
    except (KeyError, TypeError, ValueError):
        return  # An unkeyable chart has nothing cached under it.
    with _mem_lock:
        _mem.pop(key, None)
    _db_delete(key)


def invalidate_aspects(chart: dict, lang: str) -> None:
    """Forget the aspect summaries **and** every aspect's deep reading for this chart+language.

    Both, because the panel is one thing to the reader: refreshing summaries while the deep readings
    behind them stayed cached would hand back the very text they asked to be redone. The summaries
    are dropped in both shapes they are stored in — the whole-panel ``aspects`` dict and each
    ``aspect_group`` the progressive loader fetches — or a refresh would return the same summaries
    from whichever copy the client happened to ask for.
    """
    invalidate("aspects", lang, "", chart)
    for index in range(len(llm.summary_groups())):
        invalidate("aspect_group", lang, index, chart)
    for entry in llm.aspects():
        key = entry.get("key")
        if key:
            invalidate("aspect_detail", lang, key, chart)


def invalidate_dai_van(chart: dict, lang: str) -> None:
    """Forget the đại vận overview **and** every period's year-by-year detail, for the same reason.

    The overview is dropped in both shapes it is stored in — the whole-section ``dai_van`` reading
    and each ``dai_van_part`` the progressive panel fetches — or a refresh would hand back the very
    text the reader asked to be redone, from whichever copy the client happened to ask for.
    """
    invalidate("dai_van", lang, "", chart)
    try:
        parts = llm.dai_van_overview_parts(chart)
    except (KeyError, TypeError, ValueError):
        parts = []
    for part in parts:
        invalidate("dai_van_part", lang, part["id"], chart)
    try:
        periods = llm.dai_van_periods(chart)
    except (KeyError, TypeError, ValueError):
        return
    for period in periods:
        idx = period.get("index")
        if idx is not None:
            invalidate("dai_van_detail", lang, idx, chart)


def invalidate_compare(chart: dict, other_chart: dict, lang: str) -> None:
    """Forget a comparison's AI narrative **and** its deep reading, for one pair and language.

    Both, for the same reason the aspects panel drops its details: the compare panel is one thing to
    the reader, so refreshing the narrative while the "Luận giải chi tiết" behind it stayed cached
    would hand back the very text they asked to be redone.
    """
    try:
        index = _pair(other_chart)
    except (KeyError, TypeError, ValueError):
        return
    invalidate("compare", lang, index, chart)
    invalidate("compare_detail", lang, index, chart)


def invalidate_compare_detail(chart: dict, other_chart: dict, lang: str) -> None:
    """Forget just the deep comparison reading, for re-rolling it without redoing the narrative."""
    try:
        index = _pair(other_chart)
    except (KeyError, TypeError, ValueError):
        return
    invalidate("compare_detail", lang, index, chart)


def warm_compare_detail(chart: dict, other_chart: dict, deterministic: dict, lang: str) -> None:
    """Pre-generate the deep comparison reading while the reader is looking at the narrative.

    The detail is the heavy half of the compare panel and sits behind a click-to-expand, exactly
    like a đại vận period — so it is warmed exactly like one, and expanding it is then instant.
    """
    if not llm.is_enabled():
        return
    try:
        index = _pair(other_chart)
    except (KeyError, TypeError, ValueError):
        return
    _executor.submit(
        _warm_one,
        "compare_detail",
        lang,
        index,
        chart,
        lambda a=chart, b=other_chart, d=deterministic, l=lang: llm.compare_charts_detail(a, b, d, l),
    )


def warm_dai_van_overview(chart: dict, lang: str) -> None:
    """Pre-generate the đại vận overview **part by part**, in order, as one background task.

    The panel now asks for parts, so these — not the whole-section reading — are what a returning
    reader waits on. They are warmed in a single task rather than one per part because the closing
    picture is a retelling of the technical paragraphs: generated alongside them it would have
    nothing to retell, so it has to come last and be handed what the earlier parts produced.
    """
    if not llm.is_enabled():
        return
    try:
        parts = llm.dai_van_overview_parts(chart)
    except (KeyError, TypeError, ValueError):
        return
    if not parts:
        return

    def run() -> None:
        context: list[str] = []
        for part in parts:
            text = None
            try:
                _foreground_idle.wait(timeout=_WARM_YIELD_SECONDS)
                text = reading(
                    "dai_van_part", lang, part["id"], chart,
                    lambda c=chart, p=part["id"], l=lang, ctx="\n\n".join(context):
                        llm.interpret_dai_van_part(c, p, l, ctx),
                )
            except llm.LLMError:
                _log.warning("fate_reader warm miss kind=dai_van_part index=%s lang=%s",
                             part["id"], lang)
            except Exception:  # noqa: BLE001 — a warm thread must never take the process down.
                _log.exception("fate_reader warm crashed kind=dai_van_part index=%s", part["id"])
            if isinstance(text, str) and text.strip() and part["kind"] != "story":
                context.append(text)

    _executor.submit(run)


def warm_dai_van_details(chart: dict, lang: str) -> None:
    """Kick off background generation of every eligible đại vận detail for this chart+language."""
    if not llm.is_enabled():
        return
    try:
        periods = llm.dai_van_periods(chart)
    except (KeyError, TypeError, ValueError):
        return
    for period in periods:
        idx = period.get("index")
        if idx is None:
            continue
        _executor.submit(
            _warm_one,
            "dai_van_detail",
            lang,
            idx,
            chart,
            lambda c=chart, i=idx, l=lang: llm.interpret_dai_van_detail(c, i, l),
        )


def warm_aspect_summaries(chart: dict, lang: str) -> None:
    """Kick off background generation of every summary **group** for this chart+language.

    The progressive panel fetches one group per request, so these are exactly the readings the next
    visit will ask for first — warming them is what makes re-opening a saved chart show all eleven
    summaries at once instead of four calls' worth of waiting.
    """
    if not llm.is_enabled():
        return
    for index, keys in enumerate(llm.summary_groups()):
        _executor.submit(
            _warm_one,
            "aspect_group",
            lang,
            index,
            chart,
            lambda c=chart, k=list(keys), l=lang: llm.interpret_aspects_subset(c, k, l),
        )


def warm_aspect_details(chart: dict, lang: str) -> None:
    """Kick off background generation of every aspect's deep reading for this chart+language."""
    if not llm.is_enabled():
        return
    for entry in llm.aspects():
        key = entry.get("key")
        if not key:
            continue
        _executor.submit(
            _warm_one,
            "aspect_detail",
            lang,
            key,
            chart,
            lambda c=chart, k=key, l=lang: llm.interpret_aspect_detail(c, k, l),
        )


def warm_saved_chart(chart: dict, lang: str) -> None:
    """Warm everything worth pre-computing for a chart the reader just saved.

    Precomputes the đại vận overview and every period detail (the heaviest, most-complained path) plus
    each aspect's deep reading, so opening the saved chart later is instant. Bounded by the shared warm
    pool, and every task no-ops if the reading is already cached.
    """
    if not llm.is_enabled():
        return
    warm_dai_van_overview(chart, lang)
    warm_aspect_summaries(chart, lang)
    warm_dai_van_details(chart, lang)
    warm_aspect_details(chart, lang)
