import os
from pathlib import Path

import psycopg
import pytest

from tarde_tutor.database import Database

ADMIN_URL = os.environ.get("TEST_POSTGRES")
SETUP, CLEANUP = (
    (Path(__file__).parents[1] / "deploy/supabase.sql").read_text().split("-- Every night")
)


@pytest.fixture(autouse=True)
def no_settings(monkeypatch):
    for name in ("TUTOR_DB", "TUTOR_CORPUS", "TUTOR_SECRET", "TUTOR_DAILY_USD"):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture(scope="session")
def tutor_url():
    """The real setup file in a throwaway Postgres, and the tutor's own limited login."""
    # It deletes tables, so never let it near a real database.
    assert "@127.0.0.1:" in ADMIN_URL or "@localhost:" in ADMIN_URL
    with psycopg.connect(ADMIN_URL, autocommit=True) as admin:
        admin.execute("DROP SCHEMA IF EXISTS tutor CASCADE")
        admin.execute("DROP ROLE IF EXISTS tutor")
        admin.execute("DROP TABLE IF EXISTS public.user_state")
        admin.execute("CREATE TABLE public.user_state (email text)")
        admin.execute(SETUP)
        admin.execute("ALTER ROLE tutor PASSWORD 'tutor'")
    return ADMIN_URL.replace("postgres:postgres@", "tutor:tutor@")


@pytest.fixture(params=["sqlite", "postgres"])
def database(request, tmp_path):
    if request.param == "sqlite":
        return Database(tmp_path / "tutor.db")
    if not ADMIN_URL:
        pytest.skip("TEST_POSTGRES is not set")
    database = Database(request.getfixturevalue("tutor_url"))
    with database.transaction() as db:
        for table in ("questions", "days", "clients", "recent", "chunks"):
            db.execute(f"DELETE FROM {table}")
    return database
