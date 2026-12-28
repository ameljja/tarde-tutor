from concurrent.futures import ThreadPoolExecutor
from datetime import date

import pytest

from tarde_tutor.database import Database
from tarde_tutor.limits import RESERVED_USD, Limits


def test_clients_are_counted_separately_up_to_the_total(database):
    limits = Limits(database, per_client=2, per_day=3)
    assert [limits.take(c) for c in "aaabb"] == ["ok", "ok", "day", "ok", "day"]


def test_a_restart_does_not_reset_the_day(database):
    assert Limits(database, per_client=1).take("a") == "ok"
    assert Limits(database, per_client=1).take("a") == "day"


def test_the_next_day_starts_from_zero_and_forgets_who_asked(database):
    day = date(2026, 12, 28)
    limits = Limits(database, per_client=1, today=lambda: day)
    assert [limits.take("a"), limits.take("a")] == ["ok", "day"]
    day = date(2026, 12, 29)
    assert limits.take("b") == "ok"
    with database.transaction() as db:
        assert db.execute("SELECT COUNT(*) FROM clients").fetchone() == (1,)
        assert db.execute("SELECT salt FROM days ORDER BY day").fetchone() == (None,)


def test_addresses_are_not_stored(tmp_path):
    path = tmp_path / "tutor.db"
    Limits(Database(path)).take("203.0.113.7")
    assert b"203.0.113.7" not in path.read_bytes()


def test_spending_stops_at_the_daily_budget(database):
    limits = Limits(database, daily_usd=2 * RESERVED_USD, per_minute=99)
    assert limits.take("a") == "ok"
    limits.settle(0.0004)
    # The first question turned out cheap, so there is room for one more at the full price.
    assert limits.take("b") == "ok"
    # That one has not finished, or has failed, so its money stays set aside.
    assert limits.take("c") == "day"


def test_a_burst_has_to_wait_a_minute(database):
    now = 1_800_000_000.0
    limits = Limits(database, per_minute=2, clock=lambda: now)
    assert [limits.take("a") for _ in range(3)] == ["ok", "ok", "minute"]
    assert limits.take("b") == "ok"
    now += 60
    assert limits.take("a") == "ok"


@pytest.mark.parametrize(
    ("first", "second", "result"),
    [
        ("2001:db8::1", "2001:db8::ffff", "day"),
        ("2001:db8::1", "2001:db8:0:1::1", "ok"),
        ("::ffff:203.0.113.7", "203.0.113.7", "day"),
    ],
    ids=["same network", "other network", "IPv4 written as IPv6"],
)
def test_ipv6_is_counted_by_network(first, second, result):
    limits = Limits(per_client=1)
    limits.take(first)
    assert limits.take(second) == result


def test_questions_at_the_same_moment_cannot_pass_the_limit_together(database):
    limits = Limits(database, per_day=3)
    with ThreadPoolExecutor(8) as pool:
        results = list(pool.map(limits.take, [f"visitor {n}" for n in range(8)]))
    assert sorted(results) == ["day"] * 5 + ["ok"] * 3
