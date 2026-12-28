"""Score retrieval on the evaluation questions the corpus covers.

uv run tarde-eval                # dev questions, with the misses listed
uv run tarde-eval --split test   # held-out questions, scores only
uv run --extra embeddings tarde-eval --retriever hybrid
"""

import argparse
import json
from pathlib import Path

from tarde_tutor.corpus import Chunk
from tarde_tutor.search import BM25, PUBLIC_CORPUS, ROOT, Retriever, load_corpus

LIMIT = 5


def first_hit(expected: list[str], found: list[str]) -> int | None:
    """1-based position of the first expected chunk, or None if there is none."""
    return next((rank for rank, id_ in enumerate(found, start=1) if id_ in expected), None)


def load_questions(split: str) -> list[dict]:
    lines = (ROOT / "evals/questions.jsonl").read_text("utf-8").splitlines()
    return [q for q in map(json.loads, lines) if q["split"] == split]


def build_retriever(name: str, chunks: list[Chunk]) -> Retriever:
    if name == "bm25":
        return BM25(chunks)
    from tarde_tutor.embeddings import EmbeddingSearch, HybridSearch

    embeddings = EmbeddingSearch(chunks)
    return embeddings if name == "embeddings" else HybridSearch([BM25(chunks), embeddings])


def main() -> None:
    parser = argparse.ArgumentParser(description="Score retrieval on the evaluation questions.")
    parser.add_argument("--split", choices=["dev", "test"], default="dev")
    parser.add_argument("--retriever", choices=["bm25", "embeddings", "hybrid"], default="bm25")
    parser.add_argument("--corpus", type=Path, default=PUBLIC_CORPUS)
    args = parser.parse_args()

    questions = [q for q in load_questions(args.split) if q["expected"]]
    index = build_retriever(args.retriever, load_corpus(args.corpus))

    ranks = []
    for q in questions:
        found = [chunk.id for chunk, _ in index.search(q["question"], LIMIT)]
        ranks.append(rank := first_hit(q["expected"], found))
        # Misses on the held-out split stay hidden so nobody tunes on them.
        if rank is None and args.split == "dev":
            print(f"miss {q['id']}: {q['question']}\n     got {', '.join(found[:3]) or 'nothing'}")

    total = len(questions)
    hits = [r for r in ranks if r is not None]
    print(f"\n{args.retriever}, {args.split}: {total} questions")
    print(f"hit@1  {hits.count(1)}/{total} ({hits.count(1) / total:.0%})")
    print(f"hit@{LIMIT}  {len(hits)}/{total} ({len(hits) / total:.0%})")
    print(f"MRR@{LIMIT}  {sum(1 / r for r in hits) / total:.2f}")


if __name__ == "__main__":
    main()
