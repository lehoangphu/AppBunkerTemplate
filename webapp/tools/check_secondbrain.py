"""Offline checks for Second Brain's pure retrieval and answer guarantees."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from secondbrain.retrieval import ABSTAIN, rank_chunks, grounded_answer, validate_answer

rows = [{"chunk_id":"c1", "source_id":"s1", "title":"Notes", "ordinal":0, "text":"The launch date is 2030-01-02."}, {"chunk_id":"c2", "source_id":"s2", "title":"Other", "ordinal":0, "text":"A different project has no launch date."}]
evidence = rank_chunks("What is the launch date?", rows)
assert evidence and evidence[0].chunk_id == "c1"
answer = grounded_answer("What is the launch date?", evidence)
assert not answer["abstained"] and validate_answer(answer, evidence)[0]
assert grounded_answer("unrelated", []).get("answer") == ABSTAIN
assert not validate_answer({"answer":"invented", "citations":[]}, evidence)[0]
print("Second Brain retrieval/grounding checks passed")
