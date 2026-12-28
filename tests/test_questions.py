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
        # Everything has a reference answer, except what the tutor should decline.
        assert bool(q["answer"]) != q.get("off_topic", False), q["id"]
        assert not (q["expected"] and q.get("off_topic")), q["id"]


def test_judge_cases_match_the_questions():
    questions = {q["id"]: q for q in read("evals/questions.jsonl")}
    for case in read("evals/judge_cases.jsonl"):
        # Nothing about the held-out questions may leak into tuning the judge.
        assert questions[case["question"]]["split"] == "dev"
        assert questions[case["question"]]["expected"]
