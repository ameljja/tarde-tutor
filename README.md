# tarde-tutor

A Spanish tutor for Polish speakers that answers from the course content of
Tarde, a language-learning app, and links to the lessons it used.

**Status:** early. The content export works; retrieval, the `/ask` API and evals come next.

## Corpus

`data/public/corpus.jsonl` holds a slice of the course, one chunk per line. A chunk is one
teachable unit (a grammar point, a construction, a dialogue), not a fixed-size window, so
every citation points at something a learner can open. Explanations are in Polish and
examples in Spanish. `data/public-slice.json` lists what is included.

The full course is private. With a Tarde checkout next to this repo:

```bash
uv run tarde-export          # rebuild the public slice
uv run tarde-export --full   # whole course, into data/private (gitignored)
```

## Development

```bash
uv sync
uv run pytest
uv run ruff check
```
