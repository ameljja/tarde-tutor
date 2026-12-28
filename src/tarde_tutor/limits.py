"""Caps on questions and spending, so that nobody can run up the bill."""

import ipaddress
import time
from collections.abc import Callable
from datetime import UTC, date, datetime
from hashlib import sha256
from secrets import token_hex
from typing import Literal

from tarde_tutor.database import Database

PER_MINUTE = 5
PER_CLIENT = 20
PER_DAY = 500
DAILY_USD = 0.30
# More than one question can cost: MAX_TOKENS of output and five long excerpts, twice because of the
# retry. Set aside before the call, because several questions can be in progress at once.
RESERVED_USD = 0.005


def network(client: str) -> str:
    """One home or server usually has a whole /64 of IPv6 addresses to pick from."""
    try:
        address = ipaddress.ip_address(client)
    except ValueError:
        return client
    if address.version == 4:
        return client
    if address.ipv4_mapped:
        return str(address.ipv4_mapped)
    return str(ipaddress.ip_network((address, 64), strict=False))


class Limits:
    """Counts are kept in the database, so a restart or a second server does not reset them.

    Addresses are stored only as hashes with a salt that is deleted the next day.
    """

    def __init__(
        self,
        database: Database | None = None,
        *,
        per_minute: int = PER_MINUTE,
        per_client: int = PER_CLIENT,
        per_day: int = PER_DAY,
        daily_usd: float = DAILY_USD,
        today: Callable[[], date] = lambda: datetime.now(UTC).date(),
        clock: Callable[[], float] = time.time,
    ) -> None:
        self.database = database or Database()
        self.per_minute = per_minute
        self.per_client = per_client
        self.per_day = per_day
        self.daily_usd = daily_usd
        self.today = today
        self.clock = clock

    def take(self, client: str) -> Literal["ok", "minute", "day"]:
        """Count a question and set money aside for it, or say which limit it hit."""
        day, now = self.today().isoformat(), self.clock()
        with self.database.transaction() as db:
            db.execute(
                "INSERT INTO days VALUES (?, 0, ?) ON CONFLICT DO NOTHING", (day, token_hex(16))
            )
            # Changes nothing, but in Postgres it locks the row: the next question waits here until
            # this one is counted.
            usd, salt = db.execute(
                "UPDATE days SET usd = usd WHERE day = ? RETURNING usd, salt", (day,)
            ).fetchone()
            db.execute("UPDATE days SET salt = NULL WHERE day < ?", (day,))
            db.execute("DELETE FROM clients WHERE day < ?", (day,))
            db.execute("DELETE FROM recent WHERE asked_at <= ?", (now - 60,))

            client = sha256(f"{salt}{network(client)}".encode()).hexdigest()
            (burst,) = db.execute(
                "SELECT COUNT(*) FROM recent WHERE client = ?", (client,)
            ).fetchone()
            if burst >= self.per_minute:
                return "minute"
            db.execute("INSERT INTO recent VALUES (?, ?)", (client, now))

            total, mine = db.execute(
                "SELECT COALESCE(SUM(questions), 0),"
                " COALESCE(SUM(CASE WHEN client = ? THEN questions END), 0)"
                " FROM clients WHERE day = ?",
                (client, day),
            ).fetchone()
            if (
                mine >= self.per_client
                or total >= self.per_day
                or usd + RESERVED_USD > self.daily_usd
            ):
                return "day"
            db.execute(
                "INSERT INTO clients VALUES (?, ?, 1)"
                " ON CONFLICT (day, client) DO UPDATE SET questions = clients.questions + 1",
                (day, client),
            )
            db.execute("UPDATE days SET usd = usd + ? WHERE day = ?", (RESERVED_USD, day))
        return "ok"

    def settle(self, usd: float) -> None:
        """Replace the money set aside with the real cost.

        Not called when the model fails: the call may still have been billed.
        """
        with self.database.transaction() as db:
            db.execute(
                "UPDATE days SET usd = usd + ? WHERE day = ?",
                (usd - RESERVED_USD, self.today().isoformat()),
            )
