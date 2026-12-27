# Evaluation questions

`questions.jsonl`: Polish questions a learner might ask, checked against the public corpus.

- `expected`: chunks that answer the question on their own. Retrieval counts as a hit if any one
  of them is in the top results. Empty means the corpus does not cover it, so the tutor should
  say so instead of answering.
- `answer`: a short reference answer, for grading replies later.
- `split`: tune on `dev` only. `test` is for reporting.
