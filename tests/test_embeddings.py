from tarde_tutor.corpus import Chunk
from tarde_tutor.embeddings import HybridSearch


def chunk(id_):
    return Chunk(id=id_, source="grammar", kind="point", title="", section="", url="/", text="")


class Fixed:
    def __init__(self, ids):
        self.ids = ids

    def search(self, query, limit=5):
        return [(chunk(id_), 1.0) for id_ in self.ids[:limit]]


def test_hybrid_prefers_chunks_both_searches_found():
    hybrid = HybridSearch([Fixed(["a", "both"]), Fixed(["b", "both"])])
    assert [c.id for c, _ in hybrid.search("", limit=1)] == ["both"]


def test_hybrid_keeps_chunks_only_one_search_found():
    hybrid = HybridSearch([Fixed([]), Fixed(["a", "b"])])
    assert [c.id for c, _ in hybrid.search("")] == ["a", "b"]
