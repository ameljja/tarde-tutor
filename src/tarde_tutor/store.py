"""Saved questions and ratings, to see what the course is missing.

uv run tarde-gaps data/private/questions.db
"""

import argparse
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from tarde_tutor.answer import Answer

SCHEMA = """
CREATE TABLE IF NOT EXISTS questions (
    id TEXT PRIMARY KEY,
    asked_at TEXT NOT NULL,
    question TEXT NOT NULL,
    basis TEXT NOT NULL,
    answer TEXT NOT NULL,
    sources TEXT NOT NULL,
    helpful INTEGER
)"""


class Store:
    """Keeps the question and the answer, and nothing about who asked."""

    def __init__(self, path: Path) -> None:
        self.path = path
        with self._db() as db:
            db.execute(SCHEMA)

    @contextmanager
    def _db(self) -> Iterator[sqlite3.Connection]:
        # A connection per call, because the API answers on several threads.
        with closing(sqlite3.connect(self.path)) as db, db:
            yield db

    def save(self, question: str, answer: Answer) -> str:
        id_ = str(uuid4())
        sources = " ".join(s.id for s in answer.sources)
        now = datetime.now(UTC).isoformat(timespec="seconds")
        with self._db() as db:
            db.execute(
                "INSERT INTO questions VALUES (?, ?, ?, ?, ?, ?, NULL)",
                (id_, now, question, answer.basis, answer.answer, sources),
            )
        return id_

    def rate(self, id_: str, helpful: bool) -> bool:
        """False if there is no such question."""
        with self._db() as db:
            query = "UPDATE questions SET helpful = ? WHERE id = ?"
            return db.execute(query, (helpful, id_)).rowcount == 1

    def gaps(self) -> list[tuple[str, str]]:
        """Questions to look into, newest first.

        "Not found" can mean a missing topic, or a lesson that search did not find.
        """
        with self._db() as db:
            return db.execute(
                "SELECT CASE WHEN basis = 'general' THEN 'not found' ELSE 'not helpful' END,"
                " question FROM questions"
                " WHERE basis = 'general' OR (basis = 'lessons' AND helpful = 0)"
                " ORDER BY asked_at DESC"
            ).fetchall()


def main() -> None:
    parser = argparse.ArgumentParser(description="List questions the course should cover better.")
    parser.add_argument("database", type=Path)
    args = parser.parse_args()
    if not args.database.exists():
        parser.error(f"no such file: {args.database}")
    for reason, question in Store(args.database).gaps():
        print(f"{reason:15} {question}")


if __name__ == "__main__":
    main()
