"""What matters once the tutor is on the internet, behind Tarde."""

import importlib
from datetime import UTC, datetime, timedelta

import psycopg
import pytest
from fastapi.testclient import TestClient
from test_answer import QUESTION, FakeModel, tutor

from tarde_tutor.answer import Answer
from tarde_tutor.api import create_app
from tarde_tutor.limits import Limits
from tarde_tutor.search import load_corpus
from tarde_tutor.store import KEEP_DAYS, Store
from tarde_tutor.upload import download, upload

ASK = {"json": {"question": QUESTION}}


def headers(visitor="203.0.113.1", secret="s3cret"):
    return {"Authorization": f"Bearer {secret}", "X-Visitor-Address": visitor}


@pytest.mark.parametrize("sent", [{}, headers(secret="wrong"), headers(secret="hasło")])
def test_without_the_secret_nothing_is_paid_for_or_rated(sent):
    model = FakeModel()
    api = TestClient(create_app(tutor(model), secret="s3cret"))
    sent = {name: value.encode() for name, value in sent.items()}
    assert api.post("/ask", headers=sent, **ASK).status_code == 401
    assert api.post("/feedback", headers=sent, json={}).status_code == 401
    assert not model.prompts


def test_limits_count_visitors_and_not_the_website_they_came_through():
    api = TestClient(create_app(tutor(FakeModel()), Limits(per_client=1), secret="s3cret"))
    codes = [api.post("/ask", headers=headers(v), **ASK).status_code for v in "aab"]
    assert codes == [200, 429, 200]


def test_the_visitor_header_is_ignored_without_a_secret():
    api = TestClient(create_app(tutor(FakeModel()), Limits(per_client=1)))
    codes = [api.post("/ask", headers=headers(v), **ASK).status_code for v in "ab"]
    assert codes == [200, 429]


def test_a_paid_answer_is_shown_even_if_it_cannot_be_saved(database):
    class Broken(Store):
        def save(self, *args):
            raise psycopg.OperationalError("no connection")

    api = TestClient(create_app(tutor(FakeModel()), store=Broken(database)))
    reply = api.post("/ask", **ASK)
    assert (reply.status_code, reply.json()["id"]) == (200, None)


def test_old_questions_are_deleted(database):
    store = Store(database)
    answer = Answer(basis="general", answer="Tak.", sources=[])
    now = datetime.now(UTC)
    store.save("stare", answer, now - timedelta(days=KEEP_DAYS, minutes=1))
    store.save("nowe", answer, now)
    assert [question for _, question in store.gaps()] == ["nowe"]


def test_lessons_survive_the_trip_through_the_database(database):
    chunks = load_corpus()
    upload(database, chunks[:5])
    upload(database, chunks)
    assert download(database) == chunks


@pytest.mark.parametrize("missing", ["TUTOR_SECRET", "TUTOR_DB"])
def test_the_public_server_does_not_start_unprotected(monkeypatch, missing):
    monkeypatch.setenv("TUTOR_SECRET", "s3cret")
    monkeypatch.setenv("TUTOR_DB", ":memory:")
    monkeypatch.delenv(missing)
    with pytest.raises(RuntimeError, match=missing):
        importlib.import_module("tarde_tutor.server")


@pytest.mark.parametrize("database", ["postgres"], indirect=True)
def test_the_tutors_login_cannot_read_the_other_app(database):
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        with database.transaction() as db:
            db.execute("SELECT * FROM public.user_state")


@pytest.mark.parametrize("database", ["postgres"], indirect=True)
def test_the_nightly_cleanup(database):
    from conftest import ADMIN_URL, CLEANUP

    yesterday, today = ((datetime.now(UTC) - timedelta(days=n)).date().isoformat() for n in (1, 0))
    answer = Answer(basis="general", answer="Tak.", sources=[])
    Store(database).save("nowe", answer)
    old = (datetime.now(UTC) - timedelta(days=KEEP_DAYS + 1)).isoformat(timespec="seconds")
    with database.transaction() as db:
        db.execute(
            "INSERT INTO questions VALUES ('1', ?, 'stare', 'general', '', '', NULL)", (old,)
        )
        for day in (yesterday, today):
            db.execute("INSERT INTO days VALUES (?, 0.1, 'salt')", (day,))
            db.execute("INSERT INTO clients VALUES (?, 'hash', 1)", (day,))
        db.execute("INSERT INTO recent VALUES ('hash', 1)")
    with psycopg.connect(ADMIN_URL) as admin:
        admin.execute(CLEANUP.split("$$")[1])
    with database.transaction() as db:
        assert db.execute("SELECT question FROM questions").fetchall() == [("nowe",)]
        assert db.execute("SELECT day FROM clients").fetchall() == [(today,)]
        assert db.execute("SELECT * FROM recent").fetchall() == []
        assert db.execute("SELECT day, usd, salt FROM days ORDER BY day").fetchall() == [
            (yesterday, 0.1, None),
            (today, 0.1, "salt"),
        ]
