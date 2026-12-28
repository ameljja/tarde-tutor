"""HTTP API: POST /ask {"question": "..."} and POST /feedback {"id": "...", "helpful": true}

uv run --env-file .env uvicorn --factory tarde_tutor.api:create_app

TUTOR_CORPUS selects another corpus file; the default is the public one.
TUTOR_DB is a SQLite file for questions and ratings; without it nothing is saved.
"""

import logging
import os
import time
from collections import Counter
from datetime import UTC, date, datetime
from pathlib import Path
from threading import Lock
from typing import Annotated
from uuid import UUID

from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel, StringConstraints

from tarde_tutor.answer import Answer, Claude, ModelError, Tutor
from tarde_tutor.search import BM25, PUBLIC_CORPUS, load_corpus
from tarde_tutor.store import Store

# Goes through uvicorn's handler, so it shows up without any logging setup.
log = logging.getLogger("uvicorn.error")

MAX_QUESTION = 300
PER_CLIENT = 20
PER_DAY = 500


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


class DailyLimit:
    """Caps questions per client and overall, so nobody can run up the bill.

    Kept in memory: it resets on restart and assumes a single server process.
    """

    def __init__(self, per_client: int, total: int) -> None:
        self.per_client = per_client
        self.total = total
        self.day: date | None = None
        self.used: Counter[str] = Counter()
        self.lock = Lock()

    def take(self, client: str) -> bool:
        with self.lock:
            if (today := datetime.now(UTC).date()) != self.day:
                self.day = today
                self.used.clear()
            if self.used[client] >= self.per_client or self.used.total() >= self.total:
                return False
            self.used[client] += 1
            return True


def create_app(
    tutor: Tutor | None = None, limit: DailyLimit | None = None, store: Store | None = None
) -> FastAPI:
    app = FastAPI(title="tarde-tutor")
    if tutor is None:
        corpus = Path(os.environ.get("TUTOR_CORPUS", PUBLIC_CORPUS))
        tutor = Tutor(BM25(load_corpus(corpus)), Claude())
    limit = limit or DailyLimit(PER_CLIENT, PER_DAY)
    if store is None and (path := os.environ.get("TUTOR_DB")):
        store = Store(Path(path))

    @app.post("/ask")
    def ask(body: Question, request: Request) -> Reply:
        if not limit.take(request.client.host if request.client else "unknown"):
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
        id_ = store.save(body.question, answer) if store else None
        return Reply(**answer.model_dump(), id=id_)

    @app.post("/feedback", status_code=204)
    def feedback(body: Feedback) -> None:
        if not store or not store.rate(str(body.id), body.helpful):
            raise HTTPException(404, "Nie ma takiej odpowiedzi.")

    return app
