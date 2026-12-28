"""Saved questions and ratings, to see what the course is missing.

uv run tarde-gaps data/private/questions.db
"""

import argparse
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

from tarde_tutor.answer import Answer
from tarde_tutor.database import Database

# deploy/supabase.sql deletes on a schedule too, for when nobody asks anything.
KEEP_DAYS = 90


class Store:
    """Keeps the question and the answer, and nothing about who asked."""

    def __init__(self, database: Database) -> None:
        self.database = database

    def save(self, question: str, answer: Answer, now: datetime | None = None) -> str:
        id_ = str(uuid4())
        now = now or datetime.now(UTC)
        oldest = now - timedelta(days=KEEP_DAYS)
        with self.database.transaction() as db:
            db.execute(
                "DELETE FROM questions WHERE asked_at < ?", (oldest.isoformat(timespec="seconds"),)
            )
            db.execute(
                "INSERT INTO questions VALUES (?, ?, ?, ?, ?, ?, NULL)",
                (
                    id_,
                    now.isoformat(timespec="seconds"),
                    question,
                    answer.basis,
                    answer.text,
                    " ".join(s.id for s in answer.sources),
                ),
            )
        return id_

    def rate(self, id_: str, helpful: bool) -> bool:
        """False if there is no such question."""
        with self.database.transaction() as db:
            query = "UPDATE questions SET helpful = ? WHERE id = ?"
            return db.execute(query, (int(helpful), id_)).rowcount == 1

    def gaps(self) -> list[tuple[str, str]]:
        """Questions to look into, newest first.

        "Not found" can mean a missing topic, or a lesson that search did not find.
        """
        with self.database.transaction() as db:
            return db.execute(
                "SELECT CASE WHEN basis = 'general' THEN 'not found' ELSE 'not helpful' END,"
                " question FROM questions"
                " WHERE basis = 'general' OR (basis = 'lessons' AND helpful = 0)"
                " ORDER BY asked_at DESC"
            ).fetchall()


def main() -> None:
    parser = argparse.ArgumentParser(description="List questions the course should cover better.")
    parser.add_argument("file", type=Path, nargs="?", help="SQLite file; default: TUTOR_DB")
    args = parser.parse_args()
    target = str(args.file or os.environ.get("TUTOR_DB", ""))
    if not target:
        parser.error("give a file or set TUTOR_DB")
    database_url = target.startswith(("postgres://", "postgresql://"))
    if not database_url and not Path(target).exists():
        parser.error(f"no such file: {target}")
    for reason, question in Store(Database(target)).gaps():
        print(f"{reason:15} {question}")


if __name__ == "__main__":
    main()
