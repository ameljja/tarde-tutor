# tarde-tutor

A Spanish tutor for Polish speakers. It answers questions from the lessons of
[**Tarde**](https://tarde.app), my language-learning app, and links to the exact section it used.

A learner types a question the way people really do, without diacritics or punctuation:

> por czy para jak dziekuje
> <br><sub>("por or para when I say thanks")</sub>

and the search finds the lesson that explains it,
[Por czy para?](https://tarde.app/pl/gramatyka/przyimki#p-por-para):

[![The "Por czy para?" section in Tarde](docs/tarde-por-para.png)](https://tarde.app/pl/gramatyka/przyimki#p-por-para)

## Status

Work in progress. Today the repo has the corpus, the evaluation set and a keyword search
baseline. It does not generate answers yet.

- [x] Corpus export from Tarde, one chunk per teachable unit
- [x] Evaluation questions, including ones the course does not cover
- [x] BM25 baseline
- [ ] Multilingual embeddings and hybrid search
- [ ] `/ask` API: answers with citations, and "not in the course" when nothing fits
- [ ] Answer evaluation, with cost and latency
- [ ] Tools for the dictionary and verb conjugation
- [ ] "Ask" box in Tarde

## How it works

```mermaid
flowchart LR
    A[Tarde lessons] --> B[Chunks with links]
    B --> C[Search]
    Q[Question in Polish] --> C
    C --> D[LLM]
    D --> E[Answer with links to Tarde]
    F[Evaluation questions] -.-> C
    F -.-> D
    classDef planned stroke-dasharray: 5 5
    class D,E planned
```

Dashed boxes are planned.

**Chunks follow the lessons, not a character count.** Each one is a grammar point, a
construction, a dialogue or a lesson's word list, so a citation always opens something a learner
can read. Explanations are in Polish and examples in Spanish. Phonetic transcription is left out
of the indexed text.

**Search is measured before any answers are generated.** When the tutor gets something wrong, it
should be clear whether it failed to find the lesson or misread it.

**Some questions have no answer in the corpus.** The tutor has to say so instead of guessing.

## Results

Search quality on the 18 development questions that the corpus covers:

| Search | Right chunk first | Right chunk in top 5 | MRR@5 |
|---|---|---|---|
| BM25 (keywords) | 11/18 (61%) | 17/18 (94%) | 0.73 |

Read this as a starting point:

- The public corpus is small (107 chunks). On the full course (375 chunks) the same questions
  score 14/18 in the top 5.
- The questions were written with the lessons at hand, which makes them easier than real ones.
- BM25 only matches words. It misses "zgubilam sie" ("I got lost", said by a woman) because the
  lesson has the masculine "zgubiłem się".
- It always returns something, even for questions the course does not cover.

Another 9 questions, 7 of them covered by the corpus, are held out and have not been scored yet.
See [`evals/`](evals/README.md).

## Try it

Needs [uv](https://docs.astral.sh/uv/). No API keys.

```bash
git clone https://github.com/ameljja/tarde-tutor.git
cd tarde-tutor
uv run tarde-search "por czy para jak dziekuje"
uv run tarde-eval
```

Tests and lint: `uv run pytest` and `uv run ruff check`.

## Data

`data/public/corpus.jsonl` is a slice of the Spanish course: prepositions, pronouns, *ser* and
*estar*, past tenses, and everyday situations such as a café or a doctor's visit.
[`data/public-slice.json`](data/public-slice.json) lists what is included. The texts come from
Tarde and are not licensed for reuse.

The full course lives in Tarde's private repository. With a checkout of it next to this one,
`uv run tarde-export` rebuilds the slice, and `--full` exports everything to `data/private`, which
Git ignores.
