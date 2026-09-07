"""Deterministic lexical retrieval and strict grounded answer validation."""
from dataclasses import dataclass
import re
from collections import Counter

STOP = {"the", "and", "for", "that", "this", "with", "from", "what", "when", "where", "how", "are", "was", "were", "you", "your"}
WORD = re.compile(r"[\w']+", re.UNICODE)
ABSTAIN = "I could not verify that from your sources."

@dataclass(frozen=True)
class Evidence:
    chunk_id: str
    source_id: str
    title: str
    text: str
    score: float
    ordinal: int


def terms(text):
    return [w.lower() for w in WORD.findall(text or "") if len(w) > 1 and w.lower() not in STOP]


def rank_chunks(query, rows, limit=8):
    q = Counter(terms(query))
    if not q:
        return []
    result = []
    for row in rows:
        words = Counter(terms(row.get("text", "")))
        overlap = sum(min(count, words[word]) for word, count in q.items())
        if not overlap:
            continue
        density = overlap / max(1, sum(q.values()))
        title_bonus = 0.15 if any(word in terms(row.get("title", "")) for word in q) else 0
        result.append(Evidence(str(row["chunk_id"]), str(row["source_id"]), row.get("title", ""), row.get("text", ""), overlap + density + title_bonus, int(row.get("ordinal", 0))))
    return sorted(result, key=lambda e: (-e.score, e.title.lower(), e.ordinal, e.chunk_id))[:limit]


def exact_quote(quote, evidence):
    return bool(quote and any(quote in e.text for e in evidence))


def grounded_answer(query, evidence):
    """Return a bounded answer assembled only from exact source text."""
    if not evidence:
        return {"answer": ABSTAIN, "abstained": True, "reason": "insufficient_evidence", "citations": []}
    selected = evidence[:3]
    citations = [{"chunkId": e.chunk_id, "sourceId": e.source_id, "title": e.title, "quote": e.text[:500], "rank": i + 1} for i, e in enumerate(selected)]
    answer = "\n\n".join(f"{e.title}: {e.text[:500]} [{i + 1}]" for i, e in enumerate(selected))
    return {"answer": answer, "abstained": False, "reason": None, "citations": citations}


def validate_answer(payload, evidence):
    if not isinstance(payload, dict) or not isinstance(payload.get("answer"), str):
        return False, "malformed"
    if payload.get("abstained"):
        return payload.get("answer") == ABSTAIN, "abstained"
    citations = payload.get("citations")
    if not isinstance(citations, list) or not citations:
        return False, "missing_citations"
    by_id = {e.chunk_id: e for e in evidence}
    for citation in citations:
        if not isinstance(citation, dict):
            return False, "invalid_citation"
        evidence_item = by_id.get(citation.get("chunkId"))
        if evidence_item is None or not exact_quote(citation.get("quote", ""), [evidence_item]):
            return False, "invalid_citation"
    return True, "ok"
