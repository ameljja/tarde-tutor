"""Keyword search (BM25) over the corpus: the baseline other retrievers have to beat.

uv run tarde-search "por czy para jak dziekuje"
"""

import argparse
import math
import re
import unicodedata
from collections import Counter
from pathlib import Path
from typing import Protocol

from tarde_tutor.corpus import Chunk

ROOT = Path(__file__).resolve().parents[2]
PUBLIC_CORPUS = ROOT / "data/public/corpus.jsonl"

Match = tuple[Chunk, float]


class Retriever(Protocol):
    def search(self, query: str, limit: int = 5) -> list[Match]: ...


def load_corpus(path: Path = PUBLIC_CORPUS) -> list[Chunk]:
    return [Chunk.model_validate_json(line) for line in path.read_text("utf-8").splitlines()]


def tokenize(text: str) -> list[str]:
    """Lowercase words without diacritics, which people often leave out when typing."""
    # NFKD splits "ó" into "o" plus a combining mark, but leaves the Polish "ł" alone.
    decomposed = unicodedata.normalize("NFKD", text.lower().replace("ł", "l"))
    return re.findall(r"\w+", "".join(c for c in decomposed if not unicodedata.combining(c)))


class BM25:
    def __init__(self, chunks: list[Chunk], k1: float = 1.5, b: float = 0.75) -> None:
        self.chunks = chunks
        self.k1 = k1
        self.b = b
        self.counts = [Counter(tokenize(c.text)) for c in chunks]
        self.lengths = [c.total() for c in self.counts]
        self.average_length = sum(self.lengths) / len(chunks)
        frequency = Counter(term for counts in self.counts for term in counts)
        self.idf = {
            term: math.log(1 + (len(chunks) - n + 0.5) / (n + 0.5)) for term, n in frequency.items()
        }

    def _score(self, terms: set[str], index: int) -> float:
        counts = self.counts[index]
        norm = self.k1 * (1 - self.b + self.b * self.lengths[index] / self.average_length)
        return sum(
            self.idf[t] * counts[t] * (self.k1 + 1) / (counts[t] + norm)
            for t in terms & counts.keys()
        )

    def search(self, query: str, limit: int = 5) -> list[Match]:
        """Best matches first. Chunks that share no word with the query are left out."""
        terms = set(tokenize(query))
        scored = [(chunk, self._score(terms, i)) for i, chunk in enumerate(self.chunks)]
        matches = [match for match in scored if match[1] > 0]
        return sorted(matches, key=lambda match: match[1], reverse=True)[:limit]


def main() -> None:
    parser = argparse.ArgumentParser(description="Search the public corpus by keywords.")
    parser.add_argument("query")
    args = parser.parse_args()
    for chunk, score in BM25(load_corpus()).search(args.query):
        print(f"{score:5.1f}  {chunk.id}  {chunk.title}")


if __name__ == "__main__":
    main()
