"""One small interface to SQLite (a file or memory) and Postgres.

The queries use only what both understand, with ? for parameters.
"""

import sqlite3
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from threading import Lock
from typing import Any, Protocol

import psycopg

# Postgres gets the same tables, and its access rules, from deploy/supabase.sql.
SCHEMA = """
CREATE TABLE IF NOT EXISTS questions (
    id TEXT PRIMARY KEY,
    asked_at TEXT NOT NULL,
    question TEXT NOT NULL,
    basis TEXT NOT NULL,
    answer TEXT NOT NULL,
    sources TEXT NOT NULL,
    helpful INTEGER
);
CREATE TABLE IF NOT EXISTS days (day TEXT PRIMARY KEY, usd REAL NOT NULL, salt TEXT);
CREATE TABLE IF NOT EXISTS clients (
    day TEXT NOT NULL, client TEXT NOT NULL, questions INTEGER NOT NULL,
    PRIMARY KEY (day, client)
);
CREATE TABLE IF NOT EXISTS recent (client TEXT NOT NULL, asked_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS chunks (position INTEGER PRIMARY KEY, data TEXT NOT NULL);
"""

ERRORS = (sqlite3.Error, psycopg.Error)


class Cursor(Protocol):
    rowcount: int

    def fetchone(self) -> Any: ...
    def fetchall(self) -> list[Any]: ...


class Connection(Protocol):
    def execute(self, query: str, values: Sequence[Any] = ()) -> Cursor: ...


class _Postgres:
    def __init__(self, connection: psycopg.Connection) -> None:
        self.connection = connection

    def execute(self, query: str, values: Sequence[Any] = ()) -> Cursor:
        return self.connection.execute(query.replace("?", "%s"), values)


class Database:
    def __init__(self, target: str | Path = ":memory:") -> None:
        """`target` is a file, or a postgresql:// address."""
        self.url = target if str(target).startswith(("postgres://", "postgresql://")) else None
        if self.url is None:
            self.lock = Lock()
            self.sqlite = sqlite3.connect(target, check_same_thread=False, isolation_level=None)
            self.sqlite.executescript(SCHEMA)

    @contextmanager
    def transaction(self) -> Iterator[Connection]:
        """Saves everything at the end, or nothing if there was an error."""
        if self.url:
            # A connection per transaction: on a serverless host a kept one can be dead by the next
            # question. Supabase's pooler does not support prepared statements.
            with psycopg.connect(self.url, prepare_threshold=None, connect_timeout=10) as db:
                yield _Postgres(db)
            return
        with self.lock:
            # IMMEDIATE, so that two server processes cannot both take the last question.
            self.sqlite.execute("BEGIN IMMEDIATE")
            try:
                yield self.sqlite
                self.sqlite.execute("COMMIT")
            except BaseException:
                self.sqlite.execute("ROLLBACK")
                raise
