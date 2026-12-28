"""Search by meaning, and a hybrid of that with keyword search.

Needs the optional dependencies: uv sync --extra embeddings
"""

from tarde_tutor.corpus import Chunk
from tarde_tutor.search import Match, Retriever

# Pinned so that the scores in the README stay reproducible.
MODEL = "intfloat/multilingual-e5-base"
REVISION = "d128750597153bb5987e10b1c3493a34e5a4502a"


class EmbeddingSearch:
    def __init__(self, chunks: list[Chunk]) -> None:
        # Imported here because it is optional and slow to load.
        from sentence_transformers import SentenceTransformer

        self.chunks = chunks
        self.model = SentenceTransformer(MODEL, revision=REVISION)
        # E5 models are trained with these prefixes and score worse without them.
        self.vectors = self._encode([f"passage: {c.text}" for c in chunks])

    def _encode(self, texts: list[str]):
        return self.model.encode(texts, normalize_embeddings=True, show_progress_bar=False)

    def search(self, query: str, limit: int = 5) -> list[Match]:
        # The vectors are normalized, so the dot product is the cosine similarity.
        scores = self.vectors @ self._encode([f"query: {query}"])[0]
        best = scores.argsort()[::-1][:limit]
        return [(self.chunks[i], float(scores[i])) for i in best]


class HybridSearch:
    """Reciprocal rank fusion: combines positions, since the raw scores are not comparable."""

    def __init__(self, retrievers: list[Retriever], k: int = 60, depth: int = 20) -> None:
        self.retrievers = retrievers
        self.k = k
        self.depth = depth

    def search(self, query: str, limit: int = 5) -> list[Match]:
        chunks: dict[str, Chunk] = {}
        scores: dict[str, float] = {}
        for retriever in self.retrievers:
            for rank, (chunk, _) in enumerate(retriever.search(query, self.depth), start=1):
                chunks[chunk.id] = chunk
                scores[chunk.id] = scores.get(chunk.id, 0) + 1 / (self.k + rank)
        best = sorted(scores, key=scores.__getitem__, reverse=True)[:limit]
        return [(chunks[id_], scores[id_]) for id_ in best]
