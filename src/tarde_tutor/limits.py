"""Caps on questions and spending, so that nobody can run up the bill."""

import ipaddress
import sqlite3
import time
from collections import defaultdict, deque
from collections.abc import Callable
from datetime import UTC, date, datetime
from hashlib import sha256
from pathlib import Path
from secrets import token_hex
from threading import Lock
from typing import Literal

PER_MINUTE = 5
PER_CLIENT = 20
PER_DAY = 500
DAILY_USD = 0.30
# More than one question can cost: MAX_TOKENS of output and five long excerpts, twice because of the
# retry. Set aside before the call, because several questions can be in progress at once.
RESERVED_USD = 0.005

SCHEMA = """
CREATE TABLE IF NOT EXISTS days (day TEXT PRIMARY KEY, usd REAL NOT NULL, salt TEXT);
CREATE TABLE IF NOT EXISTS clients (
    day TEXT NOT NULL, client TEXT NOT NULL, questions INTEGER NOT NULL,
    PRIMARY KEY (day, client)
);
"""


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
    """Daily counts survive a restart when a database is given; the per-minute one does not.

    Addresses are stored only as hashes with a salt that is deleted the next day.
    """

    def __init__(
        self,
        path: Path | None = None,
        *,
        per_minute: int = PER_MINUTE,
        per_client: int = PER_CLIENT,
        per_day: int = PER_DAY,
        daily_usd: float = DAILY_USD,
        today: Callable[[], date] = lambda: datetime.now(UTC).date(),
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.per_minute = per_minute
        self.per_client = per_client
        self.per_day = per_day
        self.daily_usd = daily_usd
        self.today = today
        self.clock = clock
        self.recent: defaultdict[str, deque[float]] = defaultdict(deque)
        self.lock = Lock()
        self.db = sqlite3.connect(path or ":memory:", check_same_thread=False, isolation_level=None)
        self.db.executescript(SCHEMA)

    def take(self, client: str) -> Literal["ok", "minute", "day"]:
        """Count a question and set money aside for it, or say which limit it hit."""
        client = network(client)
        with self.lock:
            if self._too_fast(client):
                return "minute"
            # IMMEDIATE, so that two server processes cannot both take the last question.
            self.db.execute("BEGIN IMMEDIATE")
            try:
                allowed = self._take_today(client)
                self.db.execute("COMMIT")
            except BaseException:
                self.db.execute("ROLLBACK")
                raise
        return "ok" if allowed else "day"

    def settle(self, usd: float) -> None:
        """Replace the money set aside with the real cost.

        Not called when the model fails: the call may still have been billed.
        """
        with self.lock:
            self.db.execute(
                "UPDATE days SET usd = usd + ? WHERE day = ?",
                (usd - RESERVED_USD, self.today().isoformat()),
            )

    def _too_fast(self, client: str) -> bool:
        now = self.clock()
        for key in [k for k, times in self.recent.items() if times[-1] <= now - 60]:
            del self.recent[key]
        times = self.recent[client]
        while times and times[0] <= now - 60:
            times.popleft()
        if len(times) >= self.per_minute:
            return True
        times.append(now)
        return False

    def _take_today(self, client: str) -> bool:
        day = self.today().isoformat()
        self.db.execute("DELETE FROM clients WHERE day <> ?", (day,))
        self.db.execute("UPDATE days SET salt = NULL WHERE day <> ?", (day,))
        self.db.execute("INSERT OR IGNORE INTO days VALUES (?, 0, ?)", (day, token_hex(16)))
        usd, salt = self.db.execute("SELECT usd, salt FROM days WHERE day = ?", (day,)).fetchone()
        client = sha256(f"{salt}{client}".encode()).hexdigest()
        total, mine = self.db.execute(
            "SELECT COALESCE(SUM(questions), 0),"
            " COALESCE(SUM(CASE WHEN client = ? THEN questions END), 0) FROM clients",
            (client,),
        ).fetchone()
        if mine >= self.per_client or total >= self.per_day or usd + RESERVED_USD > self.daily_usd:
            return False
        self.db.execute(
            "INSERT INTO clients VALUES (?, ?, 1)"
            " ON CONFLICT (day, client) DO UPDATE SET questions = questions + 1",
            (day, client),
        )
        self.db.execute("UPDATE days SET usd = usd + ? WHERE day = ?", (RESERVED_USD, day))
        return True
