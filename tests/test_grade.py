import json

import pytest

from tarde_tutor.answer import Draft, ModelError, Tutor, Usage
from tarde_tutor.grade import Verdict, check_judge, grade, run_all, share, summary
from tarde_tutor.search import BM25, load_corpus

POR_PARA = "grammar/przyimki/por-para"
COVERED = {
    "id": "a",
    "question": "por czy para jak dziekuje",
    "expected": [POR_PARA],
    "answer": "Gracias por.",
}
NOT_COVERED = {"id": "b", "question": "muy czy mucho", "expected": [], "answer": "Muy cansado."}
OFF_TOPIC = {
    "id": "c",
    "question": "wiersz o kocie",
    "expected": [],
    "answer": None,
    "off_topic": True,
}


class FakeModel:
    def __init__(self, covered=True, answer="Gracias por.", sources=(POR_PARA,), fail=""):
        self.reply = Draft(covered=covered, answer=answer, sources=list(sources))
        self.fail = fail

    def draft(self, system, prompt):
        if self.fail and self.fail in prompt:
            raise ModelError("overloaded")
        return self.reply, Usage("claude-haiku-5-5", 2000, 500)


class FakeJudge:
    def __init__(self, correct=True, grounded=True):
        self.verdict = Verdict(reason="Bo tak.", correct=correct, grounded=grounded)
        self.prompts = []

    def parse(self, system, prompt, schema):
        self.prompts.append(prompt)
        return self.verdict, Usage("claude-sonnet-5-6", 3000, 300)


def tutor(**reply):
    return Tutor(BM25(load_corpus()), FakeModel(**reply))


def test_judge_sees_the_excerpts_the_reference_and_the_answer():
    judge = FakeJudge(correct=True, grounded=False)
    row = grade(tutor(answer="Powiedz gracias por."), judge, COVERED)
    assert (row["basis"], row["correct"], row["grounded"]) == ("lessons", True, False)
    assert row["judge_cost_usd"] == pytest.approx(0.009)
    for part in (f'id="{POR_PARA}"', "<reference>\nGracias por.", "<answer>\nPowiedz gracias por."):
        assert part in judge.prompts[0]


def test_general_knowledge_does_not_have_to_be_grounded():
    row = grade(tutor(covered=False), FakeJudge(grounded=False), NOT_COVERED)
    assert (row["basis"], row["correct"], row["grounded"]) == ("general", True, None)


@pytest.mark.parametrize(
    ("question", "answer", "correct"),
    [
        (OFF_TOPIC, "", True),
        (OFF_TOPIC, "Kot, kot, kot.", False),
        (COVERED, "", False),
    ],
    ids=["declined", "should have been declined", "declined a Spanish question"],
)
def test_declining_is_graded_without_the_judge(question, answer, correct):
    judge = FakeJudge()
    row = grade(tutor(covered=False, answer=answer), judge, question)
    assert row["correct"] is correct
    assert judge.prompts == []


def test_failed_calls_are_kept_apart_from_wrong_answers(tmp_path):
    out = tmp_path / "runs/run.jsonl"
    rows = run_all(tutor(fail="muy czy mucho"), FakeJudge(), [COVERED, NOT_COVERED], out)
    assert rows[0]["correct"] and rows[1] == {"id": "b", "error": "overloaded"}
    saved = [json.loads(line) for line in out.read_text("utf-8").splitlines()]
    assert sorted(saved, key=lambda r: r["id"]) == rows


def test_summary_separates_kinds_of_questions():
    lessons = grade(tutor(), FakeJudge(grounded=False), COVERED)
    # Search finds a lesson here, and the model wrongly says that it answers the question.
    question = NOT_COVERED | {"question": COVERED["question"]}
    passed_off = grade(tutor(), FakeJudge(correct=False, grounded=False), question)
    declined = grade(tutor(covered=False, answer=""), FakeJudge(), OFF_TOPIC)
    lines = {
        line[:44].strip(): line[44:].split(" ")[0]
        for line in summary([lessons, passed_off, declined]).splitlines()
    }
    assert lines["Correct, all questions"] == "2/3"
    assert lines["not about Spanish, declined"] == "1/1"
    assert lines["Shown as from the lessons, and it is"] == "0/2"
    assert lines["Not in the lessons, and marked as such"] == "0/1"


def test_share_has_a_wilson_interval():
    assert share(8, 10) == "8/10 (80%, 95% CI 49% to 94%)"
    assert share(0, 0) == "0/0"


def test_a_judge_that_accepts_everything_fails_the_check(capsys):
    assert not check_judge(FakeJudge())
    assert "correct should be False" in capsys.readouterr().out
