import json
from pathlib import Path

ROOT = Path(__file__).parents[1]


def read(path):
    return [json.loads(line) for line in (ROOT / path).read_text("utf-8").splitlines()]


def test_questions_match_the_corpus():
    chunk_ids = {c["id"] for c in read("data/public/corpus.jsonl")}
    questions = read("evals/questions.jsonl")

    for key in ("id", "question"):
        assert len({q[key] for q in questions}) == len(questions)
    for q in questions:
        assert q["split"] in {"dev", "test"}
        assert set(q["expected"]) <= chunk_ids, q["id"]
        # A question has a reference answer exactly when the corpus covers it.
        assert bool(q["expected"]) == bool(q["answer"]), q["id"]
