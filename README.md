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

Work in progress. Today the repo has the corpus, the evaluation set and three kinds of
search. It does not generate answers yet.

- [x] Corpus export from Tarde, one chunk per teachable unit
- [x] Evaluation questions, including ones the course does not cover
- [x] BM25 baseline
- [x] Multilingual embeddings and hybrid search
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
| Embeddings ([multilingual-e5-base](https://huggingface.co/intfloat/multilingual-e5-base)) | 12/18 (67%) | 16/18 (89%) | 0.74 |
| **Hybrid** (both, reciprocal rank fusion) | **13/18 (72%)** | **17/18 (94%)** | **0.82** |

The same questions on the full course, which is 3.5 times larger:

| Search | Right chunk first | Right chunk in top 5 | MRR@5 |
|---|---|---|---|
| BM25 | 8/18 (44%) | 14/18 (78%) | 0.57 |
| Embeddings | 7/18 (39%) | 12/18 (67%) | 0.48 |
| **Hybrid** | **12/18 (67%)** | 14/18 (78%) | **0.71** |

Embeddings alone lose to keywords on the full course, but the two make different mistakes, so
combining them puts the right lesson first more often. It does not find more of them.

Read this as a starting point:

- With 18 questions, one question is worth almost 6 points, and the model was chosen on these
  same questions.
- Expected chunks are labelled for the public corpus only, so a good match from elsewhere in the
  full course counts as a miss.
- The questions were written with the lessons at hand, which makes them easier than real ones.
- Every search always returns something, even for questions the course does not cover.

Another 9 questions, 7 of them covered by the corpus, are held out and have not been scored yet.
See [`evals/`](evals/README.md).

## Try it

Needs [uv](https://docs.astral.sh/uv/). No API keys.

```bash
git clone https://github.com/ameljja/tarde-tutor.git
cd tarde-tutor
uv run tarde-search "por czy para jak dziekuje"
uv run tarde-eval

# Downloads PyTorch and a 1.1 GB model on first use
uv run --extra embeddings tarde-eval --retriever hybrid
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
