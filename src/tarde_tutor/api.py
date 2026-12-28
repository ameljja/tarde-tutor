"""HTTP API: POST /ask {"question": "..."}

uv run --env-file .env uvicorn --factory tarde_tutor.api:create_app
"""

import logging
import time
from collections import Counter
from datetime import UTC, date, datetime
from threading import Lock
from typing import Annotated

from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel, StringConstraints

from tarde_tutor.answer import Answer, Claude, ModelError, Tutor
from tarde_tutor.search import BM25, load_corpus

# Goes through uvicorn's handler, so it shows up without any logging setup.
log = logging.getLogger("uvicorn.error")

MAX_QUESTION = 300
PER_CLIENT = 20
PER_DAY = 500


class Question(BaseModel):
    question: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=3, max_length=MAX_QUESTION)
    ]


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


def create_app(tutor: Tutor | None = None, limit: DailyLimit | None = None) -> FastAPI:
    app = FastAPI(title="tarde-tutor")
    tutor = tutor or Tutor(BM25(load_corpus()), Claude())
    limit = limit or DailyLimit(PER_CLIENT, PER_DAY)

    @app.post("/ask")
    def ask(body: Question, request: Request) -> Answer:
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
            "answered covered=%s cost_usd=%.5f seconds=%.1f",
            answer.covered,
            usage.cost_usd if usage else 0,
            time.perf_counter() - started,
        )
        return answer

    return app
