"""The ledger's single SQLite connection.

SQLite allows one writer at a time, so the whole app shares one connection behind a lock.
Foreign keys are enforced, and the default rollback journal (not WAL) keeps the ``.db`` file
complete whenever the backend is idle, so it can simply be copied.
"""

from __future__ import annotations

import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime
from pathlib import Path

_TIMESTAMP_FORMAT = "%Y-%m-%dT%H:%M:%S.%fZ"


def ensure_parent_directory(path: Path) -> None:
    """Creates the folder that holds the database file; SQLite creates the file but not folders."""
    path.absolute().parent.mkdir(parents=True, exist_ok=True)


class Database:
    def __init__(self, path: Path) -> None:
        self.path = path
        ensure_parent_directory(path)
        # isolation_level=None: no implicit transactions; transaction() issues BEGIN/COMMIT itself.
        self._conn = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON")
        self._conn.execute("PRAGMA busy_timeout = 5000")
        self._lock = threading.RLock()
        self._depth = 0

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """Runs the block in one transaction; nested calls join the outer one."""
        with self._lock:
            if self._depth:
                self._depth += 1
                try:
                    yield self._conn
                finally:
                    self._depth -= 1
                return
            self._conn.execute("BEGIN")
            self._depth = 1
            try:
                yield self._conn
            except BaseException:
                self._conn.execute("ROLLBACK")
                raise
            else:
                self._conn.execute("COMMIT")
            finally:
                self._depth = 0

    @contextmanager
    def read(self) -> Iterator[sqlite3.Connection]:
        """Read-only access; holds the lock so readers never interleave with a writer's transaction."""
        with self._lock:
            yield self._conn

    def close(self) -> None:
        with self._lock:
            self._conn.close()


# --- Storage formats: fixed-width ISO text, so text order equals time order. -----------------


def date_to_db(value: date | None) -> str | None:
    return None if value is None else value.isoformat()


def date_from_db(text: str | None) -> date | None:
    return None if text is None else date.fromisoformat(text)


def timestamp_to_db(value: datetime | None) -> str | None:
    """UTC, microseconds, ``Z`` suffix: ``2026-11-04T19:22:48.189000Z``."""
    if value is None:
        return None
    if value.tzinfo is not None:
        value = value.astimezone(UTC).replace(tzinfo=None)
    return value.strftime(_TIMESTAMP_FORMAT)


def timestamp_from_db(text: str | None) -> datetime | None:
    if text is None:
        return None
    return datetime.strptime(text, _TIMESTAMP_FORMAT).replace(tzinfo=UTC)


def now_utc() -> datetime:
    """Microsecond precision, matching what the database stores."""
    return datetime.now(UTC)
