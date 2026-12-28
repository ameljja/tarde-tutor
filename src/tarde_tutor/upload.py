"""Copies a corpus file into the database, for a server that cannot have the file.

TUTOR_DB=postgresql://... uv run tarde-upload data/private/corpus.jsonl

Running servers keep the lessons they started with until they are restarted.
"""

import argparse
import os
from pathlib import Path

from tarde_tutor.corpus import Chunk
from tarde_tutor.database import Database
from tarde_tutor.search import load_corpus


def upload(database: Database, chunks: list[Chunk]) -> None:
    rows = [value for n, chunk in enumerate(chunks) for value in (n, chunk.model_dump_json())]
    with database.transaction() as db:
        db.execute("DELETE FROM chunks")
        # One statement: a round trip per chunk would be slow over the network.
        db.execute("INSERT INTO chunks VALUES " + ", ".join(["(?, ?)"] * len(chunks)), rows)


def download(database: Database) -> list[Chunk]:
    with database.transaction() as db:
        rows = db.execute("SELECT data FROM chunks ORDER BY position").fetchall()
    if not rows:
        raise ValueError("No lessons in the database. Run tarde-upload first.")
    return [Chunk.model_validate_json(data) for (data,) in rows]


def main() -> None:
    parser = argparse.ArgumentParser(description="Copy a corpus file into the database.")
    parser.add_argument("corpus", type=Path)
    args = parser.parse_args()
    if not os.environ.get("TUTOR_DB"):
        parser.error("set TUTOR_DB")
    chunks = load_corpus(args.corpus)
    upload(Database(os.environ["TUTOR_DB"]), chunks)
    print(f"{len(chunks)} chunks uploaded")


if __name__ == "__main__":
    main()
