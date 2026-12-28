import sqlite3
from contextlib import closing

import pytest
from fastapi.testclient import TestClient

from tarde_tutor.answer import NOT_SPANISH, Claude, Compared, Draft, ModelError, Tutor, Usage
from tarde_tutor.api import MAX_QUESTION, create_app
from tarde_tutor.limits import RESERVED_USD, Limits
from tarde_tutor.search import BM25, load_corpus
from tarde_tutor.store import Store

QUESTION = "por czy para jak dziekuje"
POR_PARA = "grammar/przyimki/por-para"


class FakeModel:
    def __init__(self, covered=True, answer="Gracias por.", sources=(POR_PARA,), error=None):
        self.reply = Draft(covered=covered, answer=answer, sources=list(sources))
        self.error = error
        self.prompts = []

    def draft(self, system, prompt):
        self.prompts.append(prompt)
        if self.error:
            raise self.error
        return self.reply, Usage("claude-haiku-5-5", 2000, 500)


def tutor(model):
    return Tutor(BM25(load_corpus()), model)


def test_answer_links_to_the_lesson():
    model = FakeModel()
    answer, usage = tutor(model).ask(QUESTION)
    assert answer.basis == "lessons"
    assert [s.url for s in answer.sources] == ["https://tarde.app/pl/gramatyka/przyimki#p-por-para"]
    assert usage.cost_usd == pytest.approx(0.00045)
    assert QUESTION in model.prompts[0] and f'id="{POR_PARA}"' in model.prompts[0]


@pytest.mark.parametrize(
    "model",
    [
        FakeModel(covered=False),
        FakeModel(sources=[]),
        FakeModel(sources=["grammar/made-up"]),
    ],
    ids=["not covered", "no source", "invented source"],
)
def test_answers_without_a_lesson_are_marked(model):
    answer, _ = tutor(model).ask(QUESTION)
    assert (answer.basis, answer.answer, answer.sources) == ("general", "Gracias por.", [])


@pytest.mark.parametrize("covered", [True, False])
def test_compared_forms_stay_apart_and_are_saved_whole(covered, tmp_path):
    model = FakeModel(covered=covered, answer="Por to powód, para to cel.")
    model.reply.compared = [
        Compared(form=form, use="Tak.", example=f"Es {form} ti.", translation="To dla ciebie.")
        for form in ("por", "para")
    ]
    path = tmp_path / "questions.db"
    api = client(model, store=Store(path))
    reply = api.post("/ask", json={"question": "por a para"}).json()
    assert [c["form"] for c in reply["compared"]] == ["por", "para"]
    with closing(sqlite3.connect(path)) as db:
        (saved,) = db.execute("SELECT answer FROM questions").fetchone()
    assert saved.splitlines()[0] == "Por to powód, para to cel."
    assert saved.splitlines()[2] == "para: Tak. Es para ti. — To dla ciebie."


def test_a_missing_key_is_explained(monkeypatch, tmp_path):
    for name in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_PROFILE"):
        monkeypatch.delenv(name, raising=False)
    # No signed-in profile either.
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    with pytest.raises(ModelError, match="No API key"):
        Claude().draft("", "hola")


def test_questions_not_about_spanish_are_declined():
    answer, _ = tutor(FakeModel(covered=False, answer=" ")).ask("xyzzy")
    assert (answer.basis, answer.answer) == ("none", NOT_SPANISH)


def client(model, per_client=5, total=5, store=None):
    return TestClient(create_app(tutor(model), Limits(per_client=per_client, per_day=total), store))


@pytest.fixture(autouse=True)
def no_database(monkeypatch):
    monkeypatch.delenv("TUTOR_DB", raising=False)


def test_ask_endpoint():
    response = client(FakeModel()).post("/ask", json={"question": QUESTION})
    assert response.status_code == 200
    assert response.json()["sources"][0]["id"] == POR_PARA


@pytest.mark.parametrize("question", ["", "    ", "a" * (MAX_QUESTION + 1)])
def test_bad_questions_never_reach_the_model(question):
    model = FakeModel()
    assert client(model).post("/ask", json={"question": question}).status_code == 422
    assert not model.prompts


def test_model_failure_hides_the_details():
    response = client(FakeModel(error=ModelError("secret"))).post(
        "/ask", json={"question": QUESTION}
    )
    assert response.status_code == 503
    assert "secret" not in response.text


def test_limit_stops_paid_calls():
    model = FakeModel()
    api = client(model, per_client=2)
    codes = [api.post("/ask", json={"question": QUESTION}).status_code for _ in range(3)]
    assert codes == [200, 200, 429]
    assert len(model.prompts) == 2


def test_a_burst_is_told_to_wait_and_the_real_cost_is_counted():
    limits = Limits(per_minute=1)
    api = TestClient(create_app(tutor(FakeModel()), limits))
    assert api.post("/ask", json={"question": QUESTION}).status_code == 200
    refused = api.post("/ask", json={"question": QUESTION})
    assert (refused.status_code, refused.headers["retry-after"]) == (429, "60")
    assert limits.db.execute("SELECT usd FROM days").fetchone()[0] == pytest.approx(0.00045)


def test_a_failed_call_still_counts_towards_the_budget():
    limits = Limits()
    api = TestClient(create_app(tutor(FakeModel(error=ModelError("timeout"))), limits))
    assert api.post("/ask", json={"question": QUESTION}).status_code == 503
    assert limits.db.execute("SELECT usd FROM days").fetchone()[0] == pytest.approx(RESERVED_USD)


def test_gaps_are_unanswered_and_unhelpful_questions(tmp_path):
    store = Store(tmp_path / "questions.db")

    def ask(model, question, helpful=None):
        api = client(model, store=store)
        id_ = api.post("/ask", json={"question": question}).json()["id"]
        if helpful is not None:
            rated = api.post("/feedback", json={"id": id_, "helpful": helpful})
            assert rated.status_code == 204

    ask(FakeModel(), "por czy para", helpful=True)
    ask(FakeModel(), "kiedy por a kiedy para", helpful=False)
    ask(FakeModel(covered=False), "saber czy conocer", helpful=True)
    ask(FakeModel(answer=""), "jaka pogoda")
    assert sorted(store.gaps()) == [
        ("not found", "saber czy conocer"),
        ("not helpful", "kiedy por a kiedy para"),
    ]


def test_feedback_needs_a_saved_answer(tmp_path):
    body = {"id": "00000000-0000-0000-0000-000000000000", "helpful": True}
    assert client(FakeModel()).post("/feedback", json=body).status_code == 404
    store = Store(tmp_path / "questions.db")
    assert client(FakeModel(), store=store).post("/feedback", json=body).status_code == 404


def test_nothing_is_saved_without_a_database():
    assert client(FakeModel()).post("/ask", json={"question": QUESTION}).json()["id"] is None


def test_sql_in_a_question_is_only_text(tmp_path):
    question = "x', '', '', '', '', NULL); DROP TABLE questions; --"
    store = Store(tmp_path / "questions.db")
    api = client(FakeModel(covered=False), store=store)
    assert api.post("/ask", json={"question": question}).status_code == 200
    assert api.post("/ask", json={"question": "saber czy conocer"}).status_code == 200
    assert sorted(q for _, q in store.gaps()) == ["saber czy conocer", question]
