# Evaluation questions

`questions.jsonl`: Polish questions a learner might ask, checked against the public corpus.

- `expected`: chunks that answer the question on their own. Retrieval counts as a hit if any one
  of them is in the top results. Empty means the corpus does not cover it, so the answer should
  be marked as general knowledge.
- `answer`: a short reference answer for the judge. One good answer, not the only one.
- `off_topic`: the question is not about Spanish, and the tutor should decline it.
- `split`: tune on `dev` only. `test` is for reporting: it was scored once, on 2026-12-28.

| | dev | test |
|---|---|---|
| Covered by the lessons | 44 | 25 |
| Spanish, not in the lessons | 9 | 5 |
| Not about Spanish | 3 | 4 |

`judge_cases.jsonl`: answers of known quality, most of them with a planted mistake, to check the
judge before trusting its grades. `null` means either grade is defensible. They use development
questions only.

`runs/` (ignored by Git) keeps every graded answer with the judge's reason.
