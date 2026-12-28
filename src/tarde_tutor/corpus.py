"""Turns Tarde's exported course JSON into retrieval chunks.

One chunk is one teachable unit (a grammar point, a construction, a dialogue),
so a citation always points at something a learner can open and read.
"""

from collections.abc import Iterator
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

Json = dict[str, Any]
Source = Literal["grammar", "sentence-patterns", "speaking", "lessons", "sounds"]
# Each source and the exported file it comes from.
SOURCES: dict[Source, str] = {
    "grammar": "grammar.json",
    "sentence-patterns": "sentence-patterns.json",
    "speaking": "speaking.json",
    "lessons": "lessons.json",
    "sounds": "discover.json",
}

# Polish URL slugs, mirroring apps/web/src/i18n/paths.ts in the Tarde app.
PL_SLUGS: dict[Source, str] = {
    "grammar": "gramatyka",
    "sentence-patterns": "schematy",
    "speaking": "mowienie",
    "lessons": "lessons",
    "sounds": "odkrywaj/brzmienie",
}


class Example(BaseModel):
    model_config = ConfigDict(extra="forbid")

    es: str
    pl: str


class Chunk(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    source: Source
    kind: Literal[
        "point", "conjugation", "construction", "phrases", "vocab", "dialog", "letter", "notation"
    ]
    title: str
    section: str
    level: str | None = None
    # Path within the Tarde web app, used for citations.
    url: str
    # What gets indexed: Polish explanation plus Spanish examples. IPA is left out as noise.
    text: str
    examples: list[Example] = []


def _pairs(items: list[Json], es: str = "es") -> list[Example]:
    return [Example(es=i[es], pl=i["pl"]) for i in items]


def _text(*parts: str | None, examples: list[Example] | None = None) -> str:
    lines = [p for p in parts if p]
    lines += [f"- {e.es} — {e.pl}" for e in examples or []]
    return "\n".join(lines)


def _pitfall(item: Json) -> str | None:
    if not (p := item.get("pitfall")):
        return None
    return f"Częsty błąd: ✗ {p['wrong']} ✓ {p['right']} {p['why']}"


def _agreement(point: Json) -> str | None:
    if not (a := point.get("agreement")):
        return None
    return "Formy: " + ", ".join(a["stem"] + ending for ending in a["endings"])


def _category_chunks(source: Source, category: Json) -> Iterator[Chunk]:
    """Grammar and sentence patterns share one shape."""
    cid = category["id"]
    page = f"/pl/{PL_SLUGS[source]}/{cid}"
    section = category["title"]

    if table := category.get("conjugations"):
        rows = [f"{v['inf']} ({v['pl']}): {', '.join(v['forms'])}" for v in table["verbs"]]
        yield Chunk(
            id=f"{source}/{cid}/conjugation",
            source=source,
            kind="conjugation",
            title=f"{section}: {table['label']}",
            section=section,
            url=page,
            text=_text(section, category["lede"], table["label"], *rows),
        )

    for point in category["points"]:
        examples = _pairs(point["examples"])
        notes = [e["note"] for e in point["examples"] if e.get("note")]
        yield Chunk(
            id=f"{source}/{cid}/{point['id']}",
            source=source,
            kind="point",
            title=point["title"],
            section=section,
            level=point.get("tag"),
            url=f"{page}#p-{point['id']}",
            text=_text(
                f"{section}: {point['title']}",
                point["form"],
                point["rule"],
                _agreement(point),
                _pitfall(point),
                *notes,
                examples=examples,
            ),
            examples=examples,
        )


def _speaking_chunks(chapter: Json) -> Iterator[Chunk]:
    for c in chapter["constructions"]:
        examples = _pairs(c["examples"])
        yield Chunk(
            id=f"speaking/{chapter['id']}/{c['id']}",
            source="speaking",
            kind="construction",
            title=c["es"],
            section=chapter["title"],
            url=f"/pl/{PL_SLUGS['speaking']}/{chapter['id']}#{c['id']}",
            text=_text(
                f"{chapter['title']}: {c['es']} — {c['pl']}",
                c["note"],
                _pitfall(c),
                examples=examples,
            ),
            examples=examples,
        )


def _lesson_chunks(lesson: Json) -> Iterator[Chunk]:
    lid, title = lesson["id"], lesson["title"]

    def chunk(
        suffix: str, kind: Any, anchor: str, name: str, text: str, examples: list[Example]
    ) -> Chunk:
        return Chunk(
            id=f"lessons/{lid}/{suffix}",
            source="lessons",
            kind=kind,
            title=name,
            section=title,
            level=lesson["level"],
            url=f"/pl/{PL_SLUGS['lessons']}/{lid}#{anchor}",
            text=text,
            examples=examples,
        )

    if phrases := lesson["phrases"]:
        name = f"{title}: zwroty"
        lines = [
            f"- {p['es']} — {p['pl']} ({'; '.join(filter(None, [p['ctxLabel'], p.get('ctx')]))})"
            for p in phrases
        ]
        text = _text(name, lesson.get("desc"), *lines)
        yield chunk("phrases", "phrases", "lekcja-frazy", name, text, _pairs(phrases))

    if vocab := lesson["vocab"]:
        name = f"{title}: słownictwo"
        lines = [
            f"- {v['es']} — {v['pl']}. {v['use']}" + (f" ({v['usePl']})" if v.get("usePl") else "")
            for v in vocab
        ]
        yield chunk("vocab", "vocab", "lekcja-slowa", name, _text(name, *lines), _pairs(vocab))

    for n, dialog in enumerate(lesson["dialogs"], start=1):
        name = f"{title}: {dialog['accent']}"
        lines = [f"{line['who']}: {line['text']} — {line['pl']}" for line in dialog["lines"]]
        text = _text(name, *lines, *dialog["asideNotes"])
        anchor = "lekcja-dialog" if n == 1 else f"lekcja-dialog-{n}"
        yield chunk(f"dialog-{n}", "dialog", anchor, name, text, _pairs(dialog["lines"], es="text"))


def _sound_chunks(sounds: Json) -> Iterator[Chunk]:
    """One chunk per letter, joining its alphabet entry with the page's notes on tricky sounds."""
    page = f"/pl/{PL_SLUGS['sounds']}"
    letters = {item["letter"]: item for item in sounds["letters"]}
    tricky = {item["letter"]: item for item in sounds["trickySounds"]}

    # Tricky sounds also cover LL and RR, which are not letters of the alphabet.
    for letter in letters | tricky:
        entry, trap = letters.get(letter), tricky.get(letter)
        rules = trap["rules"] if trap else []
        found = _pairs([i["example"] for i in ([entry] if entry else []) + rules])
        examples = list({e.es: e for e in found}.values())
        title = f"Wymowa: {letter}"
        yield Chunk(
            id=f"sounds/{letter.lower()}",
            source="sounds",
            kind="letter",
            title=title,
            section="Wymowa",
            url=f"{page}#{'sound-tricky' if trap else 'sound-alphabet'}",
            text=_text(
                f"{title}. Jak wymawiać literę {letter} po hiszpańsku",
                trap and trap["title"],
                entry and f"Nazwa litery: {entry['name']}. Wymowa: {entry['sound']}",
                *[f"{r['context']}: {r['note']}" for r in rules],
                examples=examples,
            ),
            examples=examples,
        )

    title = "Znaki w zapisie wymowy (IPA)"
    yield Chunk(
        id="sounds/notation",
        source="sounds",
        kind="notation",
        title=title,
        section="Wymowa",
        url=f"{page}#sound-notation",
        text=_text(
            title, *[f"{s['symbol']} {s['name']}: {s['description']}" for s in sounds["symbols"]]
        ),
    )


def _select(items: dict[str, Json], wanted: list[str] | None, source: str) -> list[Json]:
    if wanted is None:
        return list(items.values())
    if missing := [i for i in wanted if i not in items]:
        raise ValueError(f"Unknown {source} ids in slice: {', '.join(missing)}")
    return [items[i] for i in wanted]


def build_chunks(
    content: dict[Source, Json], only: dict[str, list[str]] | None = None
) -> list[Chunk]:
    """Build chunks from the exported files; `only` limits them to the listed ids per source."""
    if only is not None and (unknown := set(only) - set(SOURCES)):
        raise ValueError(f"Unknown sources in slice: {', '.join(sorted(unknown))}")

    def pick(source: Source, items: dict[str, Json]) -> list[Json]:
        return _select(items, None if only is None else only.get(source, []), source)

    chunks: list[Chunk] = []
    for source in ("grammar", "sentence-patterns"):
        # A category with `redirect` is only a link to another page, with no content of its own.
        by_id = {c["id"]: c for c in content[source]["categories"] if not c.get("redirect")}
        for category in pick(source, by_id):
            chunks += _category_chunks(source, category)
    for chapter in pick("speaking", {c["id"]: c for c in content["speaking"]["chapters"]}):
        chunks += _speaking_chunks(chapter)
    for lesson in pick("lessons", content["lessons"]["lessons"]):
        chunks += _lesson_chunks(lesson)
    for page in pick("sounds", {"alphabet": content["sounds"]["sounds"]}):
        chunks += _sound_chunks(page)

    ids = [c.id for c in chunks]
    if duplicates := {i for i in ids if ids.count(i) > 1}:
        raise ValueError(f"Duplicate chunk ids: {', '.join(sorted(duplicates))}")
    return chunks
