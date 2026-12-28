"""HTTP API: POST /ask {"question": "..."} and POST /feedback {"id": "...", "helpful": true}

uv run --env-file .env uvicorn --factory tarde_tutor.api:create_app

TUTOR_CORPUS selects another corpus file, or "database" for the lessons that tarde-upload put there;
the default is the public one.
TUTOR_DB is a SQLite file or a postgresql:// address for questions, ratings and limits; without it
nothing is saved and a restart resets the limits.
TUTOR_DAILY_USD is the most the model may cost in a day.
TUTOR_SECRET has to come with every request, as "Authorization: Bearer ...". The website that knows
it also says whose question it is, in X-Visitor-Address, so that limits count visitors.
"""

import logging
import os
import time
from hmac import compare_digest
from pathlib import Path
from typing import Annotated
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException, Request
from pydantic import BaseModel, StringConstraints

from tarde_tutor.answer import Answer, Claude, ModelError, Tutor
from tarde_tutor.database import ERRORS, Database
from tarde_tutor.limits import DAILY_USD, Limits
from tarde_tutor.search import BM25, PUBLIC_CORPUS, load_corpus
from tarde_tutor.store import Store
from tarde_tutor.upload import download

# Goes through uvicorn's handler, so it shows up without any logging setup.
log = logging.getLogger("uvicorn.error")

MAX_QUESTION = 300


class Question(BaseModel):
    question: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=3, max_length=MAX_QUESTION)
    ]


class Reply(Answer):
    # For rating the answer. Null when questions are not saved.
    id: str | None


class Feedback(BaseModel):
    id: UUID
    helpful: bool


def create_app(
    tutor: Tutor | None = None,
    limits: Limits | None = None,
    store: Store | None = None,
    secret: str | None = None,
) -> FastAPI:
    database = Database(os.environ["TUTOR_DB"]) if os.environ.get("TUTOR_DB") else None
    if tutor is None:
        corpus = os.environ.get("TUTOR_CORPUS", PUBLIC_CORPUS)
        if corpus != "database":
            chunks = load_corpus(Path(corpus))
        elif database:
            chunks = download(database)
        else:
            raise ValueError("TUTOR_CORPUS=database needs TUTOR_DB")
        tutor = Tutor(BM25(chunks), Claude())
    if limits is None:
        limits = Limits(database, daily_usd=float(os.environ.get("TUTOR_DAILY_USD", DAILY_USD)))
    if store is None and database:
        store = Store(database)
    secret = secret or os.environ.get("TUTOR_SECRET")

    def check_secret(request: Request) -> None:
        given = request.headers.get("Authorization", "")
        if secret and not compare_digest(given.encode(), f"Bearer {secret}".encode()):
            raise HTTPException(401, "Unauthorized")

    app = FastAPI(title="tarde-tutor", dependencies=[Depends(check_secret)])

    @app.post("/ask")
    def ask(body: Question, request: Request) -> Reply:
        # Without a secret anyone could make up this header.
        visitor = request.headers.get("X-Visitor-Address") if secret else None
        taken = limits.take(visitor or (request.client.host if request.client else "unknown"))
        if taken == "minute":
            raise HTTPException(
                429, "Za dużo pytań naraz. Spróbuj za minutę.", headers={"Retry-After": "60"}
            )
        if taken == "day":
            raise HTTPException(429, "Limit pytań na dziś się skończył. Wróć jutro.")
        started = time.perf_counter()
        try:
            answer, usage = tutor.ask(body.question)
        except ModelError as error:
            log.error("model failed: %s", error)
            raise HTTPException(503, "Nie udało się odpowiedzieć. Spróbuj za chwilę.") from error
        # The question itself is not logged: people may type something private.
        log.info(
            "answered basis=%s cost_usd=%.5f seconds=%.1f",
            answer.basis,
            usage.cost_usd,
            time.perf_counter() - started,
        )
        id_ = None
        try:
            limits.settle(usage.cost_usd)
            id_ = store.save(body.question, answer) if store else None
        except ERRORS as error:
            # The answer is already paid for, so the visitor should still get it.
            log.error("not saved: %s", type(error).__name__)
        return Reply(**answer.model_dump(), id=id_)

    @app.post("/feedback", status_code=204)
    def feedback(body: Feedback) -> None:
        if not store or not store.rate(str(body.id), body.helpful):
            raise HTTPException(404, "Nie ma takiej odpowiedzi.")

    return app
