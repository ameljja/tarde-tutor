from pathlib import Path

import pytest

from tarde_tutor.corpus import Chunk, build_chunks

CORPUS = Path(__file__).parents[1] / "data/public/corpus.jsonl"

POINT = {
    "id": "por-para",
    "title": "Por czy para?",
    "form": "por · para",
    "tag": "A2",
    "rule": "Przyczyna albo cel.",
    "examples": [{"es": "Es para ti.", "ipa": "es ˈpa.ɾa ti", "pl": "To dla ciebie."}],
    "pitfall": {"wrong": "Gracias para todo.", "right": "Gracias por todo.", "why": "Przyczyna."},
}


def content(points=(POINT,), sounds=None):
    category = {"id": "przyimki", "title": "Przyimki", "lede": "", "points": list(points)}
    redirect = {
        "id": "czasy",
        "title": "Czasy",
        "lede": "",
        "points": [POINT],
        "redirect": "/verbs",
    }
    return {
        "grammar": {"categories": [category, redirect]},
        "sentence-patterns": {"categories": []},
        "speaking": {"chapters": []},
        "lessons": {"lessons": {}},
        "sounds": {"sounds": sounds or {"letters": [], "trickySounds": [], "symbols": []}},
    }


def test_point_becomes_a_citable_chunk():
    [chunk, _] = build_chunks(content())
    assert chunk.id == "grammar/przyimki/por-para"
    assert chunk.url == "/pl/gramatyka/przyimki#p-por-para"
    assert "✗ Gracias para todo. ✓ Gracias por todo." in chunk.text
    assert "Es para ti. — To dla ciebie." in chunk.text
    assert "ˈpa.ɾa" not in chunk.text


def test_letter_joins_its_alphabet_entry_with_the_tricky_sound():
    vino = {"es": "vino", "ipa": "ˈbi.no", "pl": "wino"}
    perro = {"es": "perro", "ipa": "ˈpe.ro", "pl": "pies"}

    def trap(letter, title, note, example):
        rule = {"context": "zawsze", "ipa": "/b/", "note": note, "example": example}
        return {"letter": letter, "title": title, "rules": [rule]}

    sounds = {
        "letters": [{"letter": "V", "name": "uve", "sound": "jak „b”", "example": vino}],
        "trickySounds": [
            trap("V", "V brzmi jak B", "Nigdy jak polskie „w”.", vino),
            trap("RR", "RR mocno wibruje", "Długie.", perro),
        ],
        "symbols": [{"symbol": "β", "name": "miękkie „b”", "description": "Między samogłoskami."}],
    }
    chunks = {c.id: c for c in build_chunks(content(points=(), sounds=sounds))}
    assert list(chunks) == ["sounds/v", "sounds/rr", "sounds/notation"]
    v = chunks["sounds/v"]
    assert v.url == "/pl/odkrywaj/brzmienie#sound-tricky"
    assert "Nazwa litery: uve" in v.text and "Nigdy jak polskie „w”." in v.text
    assert v.text.count("vino") == 1
    assert "β miękkie" in chunks["sounds/notation"].text


def test_slice_leaves_out_unlisted_sources():
    assert build_chunks(content(), only={}) == []


def test_unknown_slice_id_fails():
    with pytest.raises(ValueError, match="nope"):
        build_chunks(content(), only={"grammar": ["nope"]})


def test_duplicate_ids_fail():
    with pytest.raises(ValueError, match="Duplicate"):
        build_chunks(content(points=(POINT, POINT)))


def test_committed_corpus_is_valid():
    chunks = [Chunk.model_validate_json(line) for line in CORPUS.read_text("utf-8").splitlines()]
    assert len({c.id for c in chunks}) == len(chunks) > 0
    assert "grammar/przyimki/por-para" in {c.id for c in chunks}
