from tarde_tutor.corpus import Chunk
from tarde_tutor.evaluate import first_hit
from tarde_tutor.search import BM25, tokenize


def chunk(id_, text):
    return Chunk(id=id_, source="grammar", kind="point", title="", section="", url="/", text=text)


def test_tokenize_ignores_case_and_diacritics():
    assert tokenize("Żółta ¿DÓNDE está?") == ["zolta", "donde", "esta"]


def test_rare_words_outrank_common_ones():
    index = BM25([chunk("a", "jak jak jak"), chunk("b", "jak dziekuje"), chunk("c", "jak kawa")])
    assert index.search("jak dziękuję")[0][0].id == "b"


def test_no_shared_words_means_no_results():
    assert BM25([chunk("a", "kawa")]).search("herbata") == []


def test_first_hit():
    assert first_hit(["b", "c"], ["a", "b", "c"]) == 2
    assert first_hit(["x"], ["a"]) is None
