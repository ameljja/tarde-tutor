"""HTTP API: POST /ask {"question": "..."} and POST /feedback {"id": "...", "helpful": true}

uv run --env-file .env uvicorn --factory tarde_tutor.api:create_app

TUTOR_CORPUS selects another corpus file; the default is the public one.
TUTOR_DB is a SQLite file for questions, ratings and daily limits; without it nothing is saved and
a restart resets the limits. TUTOR_DAILY_USD is the most the model may cost in a day.
"""

import logging
import os
import time
from pathlib import Path
from typing import Annotated
from uuid import UUID

from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel, StringConstraints

from tarde_tutor.answer import Answer, Claude, ModelError, Tutor
from tarde_tutor.limits import DAILY_USD, Limits
from tarde_tutor.search import BM25, PUBLIC_CORPUS, load_corpus
from tarde_tutor.store import Store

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
    tutor: Tutor | None = None, limits: Limits | None = None, store: Store | None = None
) -> FastAPI:
    app = FastAPI(title="tarde-tutor")
    if tutor is None:
        corpus = Path(os.environ.get("TUTOR_CORPUS", PUBLIC_CORPUS))
        tutor = Tutor(BM25(load_corpus(corpus)), Claude())
    path = Path(os.environ["TUTOR_DB"]) if os.environ.get("TUTOR_DB") else None
    if limits is None:
        limits = Limits(path, daily_usd=float(os.environ.get("TUTOR_DAILY_USD", DAILY_USD)))
    if store is None and path:
        store = Store(path)

    @app.post("/ask")
    def ask(body: Question, request: Request) -> Reply:
        taken = limits.take(request.client.host if request.client else "unknown")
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
        limits.settle(usage.cost_usd)
        # The question itself is not logged: people may type something private.
        log.info(
            "answered basis=%s cost_usd=%.5f seconds=%.1f",
            answer.basis,
            usage.cost_usd,
            time.perf_counter() - started,
        )
        id_ = store.save(body.question, answer) if store else None
        return Reply(**answer.model_dump(), id=id_)

    @app.post("/feedback", status_code=204)
    def feedback(body: Feedback) -> None:
        if not store or not store.rate(str(body.id), body.helpful):
            raise HTTPException(404, "Nie ma takiej odpowiedzi.")

    return app
