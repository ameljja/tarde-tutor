import pytest
from fastapi.testclient import TestClient

from tarde_tutor.answer import NOT_COVERED, Draft, ModelError, Tutor, Usage
from tarde_tutor.api import MAX_QUESTION, DailyLimit, create_app
from tarde_tutor.search import BM25, load_corpus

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
    assert answer.covered
    assert [s.url for s in answer.sources] == ["https://tarde.app/pl/gramatyka/przyimki#p-por-para"]
    assert usage.cost_usd == pytest.approx(0.00045)
    assert QUESTION in model.prompts[0] and f'id="{POR_PARA}"' in model.prompts[0]


@pytest.mark.parametrize(
    "model",
    [
        FakeModel(covered=False),
        FakeModel(answer=" "),
        FakeModel(sources=[]),
        FakeModel(sources=["grammar/made-up"]),
    ],
    ids=["not covered", "empty answer", "no source", "invented source"],
)
def test_unsupported_answers_are_not_passed_on(model):
    answer, _ = tutor(model).ask(QUESTION)
    assert (answer.covered, answer.answer, answer.sources) == (False, NOT_COVERED, [])


def test_model_is_not_called_when_search_finds_nothing():
    model = FakeModel()
    answer, usage = tutor(model).ask("xyzzy")
    assert not answer.covered and usage is None and not model.prompts


def client(model, per_client=5, total=5):
    return TestClient(create_app(tutor(model), DailyLimit(per_client, total)))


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


def test_limit_counts_clients_separately_up_to_the_total():
    limit = DailyLimit(per_client=2, total=3)
    assert [limit.take(c) for c in "aaabb"] == [True, True, False, True, False]
