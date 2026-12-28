<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/logo-dark.png">
    <img src="docs/logo-light.png" width="700" alt="tarde tutor">
  </picture>
</h1>

[![CI](https://github.com/ameljja/tarde-tutor/actions/workflows/ci.yml/badge.svg)](https://github.com/ameljja/tarde-tutor/actions/workflows/ci.yml)

A Spanish tutor for Polish speakers. It answers questions from the lessons of
[**Tarde**](https://tarde.app), my language-learning app, and links to the exact section it used.

A learner types a question the way people really do, without diacritics or punctuation. This one
asks when to use *por* and when *para*, and each form gets its own part of the answer:

<img src="docs/ask-por-para.png" width="370" alt="An answer in the chat: one sentence on the difference, then por and para separately, each with its use and an example, and a link to the lesson">

The link at the bottom opens the lesson the answer is based on,
[Por czy para?](https://tarde.app/pl/gramatyka/przyimki#p-por-para):

[![The "Por czy para?" section in Tarde](docs/tarde-por-para.png)](https://tarde.app/pl/gramatyka/przyimki#p-por-para)

On 34 questions kept aside for testing, a stronger model graded 76% of the answers as correct, and
found that every answer shown as coming from the lessons really did. An answer takes about a second
and costs $0.00035. The samples are small: [Results](#results) has the intervals, the variants that
did not help, and what still goes wrong.

## Status

Work in progress. The tutor answers questions on the command line and over HTTP. The chat in Tarde
that uses it is built, but it is not on the live site yet.

- [x] Corpus export from Tarde, one chunk per teachable unit
- [x] Evaluation questions, including ones the course does not cover
- [x] BM25 baseline
- [x] Multilingual embeddings and hybrid search
- [x] `/ask` API: answers with citations, marked when they are not from the lessons
- [x] Saved questions with ratings, to see what the course is missing
- [x] Answer evaluation script, with cost and latency
- [x] Scored answers, on development and held-out questions
- [x] Chat in Tarde, which also looks up single words in the dictionary without the model
- [ ] Chat on the live site
- [ ] Tools for the dictionary and verb conjugation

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
```

**Chunks follow the lessons, not a character count.** Each one is a grammar point, a
construction, a dialogue or a lesson's word list, so a citation always opens something a learner
can read. Explanations are in Polish and examples in Spanish. Phonetic transcription is left out
of the indexed text.

**Search is measured before any answers are generated.** When the tutor gets something wrong, it
should be clear whether it failed to find the lesson or misread it.

**Some questions have no answer in the corpus.** The model says whether the lessons cover the
question and which ones it used. An answer that cites none of the lessons it was shown is returned
as `"basis": "general"`, the model's own knowledge, and Tarde shows it with a warning.

**Those questions show what to write next.** With `TUTOR_DB` set, questions and ratings are saved
without anything about who asked, and `tarde-gaps` lists the ones the lessons did not answer or
answered badly. New lessons are still written and approved by a person.

**The daily cost has a ceiling.** Question and reply length are capped, and so are questions per
minute, per visitor and per day, and the money spent in a day ($0.30 by default). With `TUTOR_DB`
set, the limits survive a restart. Addresses are kept only as salted hashes, and only for the day.
Questions are deleted after 90 days. The log records cost and time but not the question.

## Results

### Search

On the 44 development questions that the corpus covers:

| Search | Right chunk first | Right chunk in top 5 | MRR@5 |
|---|---|---|---|
| BM25 (keywords) | 30/44 (68%) | 41/44 (93%) | 0.76 |
| Embeddings ([multilingual-e5-base](https://huggingface.co/intfloat/multilingual-e5-base)) | 26/44 (59%) | 39/44 (89%) | 0.72 |
| **Hybrid** (both, reciprocal rank fusion) | **32/44 (73%)** | **42/44 (95%)** | **0.82** |

The same questions on the full course, which is almost 4 times larger:

| Search | Right chunk first | Right chunk in top 5 | MRR@5 |
|---|---|---|---|
| BM25 | 24/44 (55%) | 36/44 (82%) | 0.64 |
| Embeddings | 17/44 (39%) | 33/44 (75%) | 0.52 |
| **Hybrid** | **26/44 (59%)** | **37/44 (84%)** | **0.70** |

Embeddings alone lose to keywords, but the two make different mistakes, so combining them does
slightly better than either.

Read this as a starting point:

- The gap between BM25 and hybrid is one or two questions, which can be chance.
- The embedding model was chosen on 18 of these questions.
- Expected chunks are labelled for the public corpus only, so a good match from elsewhere in the
  full course counts as a miss.
- The questions were written with the lessons at hand, which makes them easier than real ones.
- Every search always returns something, even for questions the course does not cover.

### Answers

Claude Haiku 5.5 with the top 5 BM25 results from the public slice, graded by Claude Sonnet 5.6.
The 34 held-out questions were scored once, after all changes to the instructions:

| | Held-out questions | 95% interval |
|---|---|---|
| **Correct, all questions** | **26/34 (76%)** | 60% to 88% |
| Covered by the lessons | 21/25 (84%) | 65% to 94% |
| Spanish, not in the lessons | 3/5 | 23% to 88% |
| Not about Spanish, declined | 2/4 | 15% to 85% |
| Shown as from the lessons, and it is | 22/22 (100%) | 85% to 100% |
| Not in the lessons, and marked as such | 5/5 | 57% to 100% |

An answer typically took 1.0 second (95th percentile 1.5) and cost $0.00035. Grading costs far more
than answering: $0.26 for this run, almost all of it the judge.

The tutor now also lists the forms separately when a learner asks how they differ. That came after
these runs, so the scores do not include it.

The variants were compared on the 56 development questions, one run each:

| Variant | Correct | From the lessons, and it is |
|---|---|---|
| First instructions, BM25, low effort | 46/56 (82%) | 34/42 (81%) |
| **New instructions, BM25, low effort** | 48/56 (86%) | 36/42 (86%) |
| New instructions, BM25, medium effort | 50/56 (89%) | 38/41 (93%) |
| New instructions, hybrid, low effort | 47/56 (84%) | 39/44 (89%) |

The simplest variant stayed, because none of the others was clearly better:

- **The differences are within noise.** Several questions passed in one run and failed in the next.
- **Hybrid search did not lead to better answers**, although it puts the right lesson first more
  often.
- **Medium effort cost and took the same as low**, so the model probably did not think any longer.

What goes wrong most, judging by the development questions:

- Rules stated too broadly, with an "always" that has exceptions.
- True rules that the model adds itself and presents as coming from the lessons.
- Refusals written in the model's own words instead of the fixed message, which count as failures.

Checking the failures also turned up two rules in the lessons that were too broad. Both were
corrected between runs, so the variants did not see exactly the same text.

Read the scores with care:

- The samples are small, and the held-out score is lower than the development ones.
- One person's project: the questions and reference answers were drafted with an AI model that had
  the lessons at hand, and no Spanish teacher has checked them.
- The judge agreed with all 12 answers of known quality, but it is strict and can be wrong.

### How answers are graded

`tarde-grade` asks every question and has a stronger model, Claude Sonnet 5.6, grade the reply
against a reference answer and the excerpts the tutor saw. It keeps apart:

- **correct**: answers the question, with no mistake in the Spanish or in the explanation
- **grounded**: an answer shown as coming from the lessons really does
- **marked**: a question the lessons do not cover is not passed off as covered
- **declined**: a question that is not about Spanish gets no answer

The judge is checked first, on answers of known quality with planted mistakes. Every score comes
with a 95% confidence interval, and failed API calls are counted apart from wrong answers.

## Try it

Needs [uv](https://docs.astral.sh/uv/). Search and its evaluation run without an API key.

```bash
git clone https://github.com/ameljja/tarde-tutor.git
cd tarde-tutor
uv run tarde-search "por czy para jak dziekuje"
uv run tarde-eval

# Downloads PyTorch and a 1.1 GB model on first use
uv run --extra embeddings tarde-eval --retriever hybrid
```

Answers use the Claude API, which is paid. Copy `.env.example` to `.env` and add your key:

```bash
uv run --env-file .env tarde-ask "por czy para jak dziekuje"

uv run --env-file .env uvicorn --factory tarde_tutor.api:create_app
curl localhost:8000/ask -H "content-type: application/json" \
  -d '{"question": "por czy para jak dziekuje"}'
```

Or run the API in Docker:

```bash
docker build -t tarde-tutor .
docker run --rm -p 8000:8000 --env-file .env tarde-tutor
```

Add `-v tutor-db:/db -e TUTOR_DB=/db/questions.db` to keep questions and ratings between runs.

Grading the answers is paid too:

```bash
uv run --env-file .env tarde-grade --check-judge
uv run --env-file .env tarde-grade
```

### On a server

`TUTOR_DB` can also be a Postgres address, for hosts that do not keep files, such as Vercel:

1. Run [`deploy/supabase.sql`](deploy/supabase.sql) in Supabase. The tutor gets its own schema and a
   login that cannot read anything else, so it can share a project with another app.
2. Copy the lessons there: `TUTOR_DB=postgresql://... uv run tarde-upload data/private/corpus.jsonl`.
3. Set `TUTOR_DB`, `TUTOR_CORPUS=database`, `TUTOR_SECRET` and `ANTHROPIC_API_KEY` on the host. The
   server does not start without the first and the third.

Only a website that knows `TUTOR_SECRET` can ask questions. It also passes on each visitor's address,
so that the limits count visitors and not the website.

### Development

Set `TUTOR_DB=data/private/questions.db` to save questions and ratings, then list the gaps with
`uv run tarde-gaps data/private/questions.db`.

To use another provider, implement the one method of `LanguageModel` in
[`answer.py`](src/tarde_tutor/answer.py).

Tests and lint: `uv run pytest` and `uv run ruff check`. GitHub Actions runs both on every push,
measures BM25 search and starts the Docker image. The tests use a fake model, so they need no key.
The Postgres tests are skipped unless `TEST_POSTGRES` points to an empty local database:

```bash
docker run --rm -d -e POSTGRES_PASSWORD=postgres -p 127.0.0.1:55432:5432 postgres:16
TEST_POSTGRES=postgresql://postgres:postgres@127.0.0.1:55432/postgres uv run pytest
```

## Data

`data/public/corpus.jsonl` is a slice of the Spanish course: prepositions, pronouns, *ser* and
*estar*, past tenses, and everyday situations such as a café or a doctor's visit.
[`data/public-slice.json`](data/public-slice.json) lists what is included. The texts come from
Tarde and are not licensed for reuse, see [License](#license).

The full course lives in Tarde's private repository. With a checkout of it next to this one,
`uv run tarde-export` rebuilds the slice, and `--full` exports everything to `data/private`, which
Git ignores.

## License

The code and the evaluation questions are under the [MIT license](LICENSE). The lesson texts in
[`data/`](data/LICENSE.md), the logo and the screenshots are not: all rights reserved.
