"""Creates and upgrades the ledger schema from the ``migrations/V<n>__<description>.sql`` scripts.

The highest applied version is kept in SQLite's ``PRAGMA user_version``. Each pending script
runs in its own transaction together with its version bump, so a failure leaves the file at
the previous version. Never edit a script once it has been applied; add a new one instead.
"""

from __future__ import annotations

import logging
import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path

from bookingapp.db import Database

log = logging.getLogger(__name__)

MIGRATIONS_DIR = Path(__file__).parent / "migrations"
_NAME = re.compile(r"^V(\d+)__(.+)\.sql$")


class MigrationError(Exception):
    """The file cannot be brought up to date; the backend must not start."""


@dataclass(frozen=True)
class Script:
    version: int
    path: Path


def scripts(directory: Path = MIGRATIONS_DIR) -> list[Script]:
    found = []
    for path in directory.glob("*.sql"):
        match = _NAME.match(path.name)
        if not match:
            raise MigrationError(f"Migration file name {path.name!r} does not match V<n>__<description>.sql")
        found.append(Script(int(match.group(1)), path))
    found.sort(key=lambda s: s.version)
    versions = [s.version for s in found]
    if len(set(versions)) != len(versions):
        raise MigrationError(f"Duplicate migration versions in {directory}")
    return found


def migrate(db: Database, directory: Path = MIGRATIONS_DIR) -> list[int]:
    """Applies every pending script; returns the versions applied."""
    with db.read() as conn:
        current = conn.execute("PRAGMA user_version").fetchone()[0]
        tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    if current == 0 and ("flyway_schema_history" in tables or "category" in tables):
        raise MigrationError(
            f"{db.path} was created by the earlier Spring Boot backend and cannot be used. "
            "Move it aside or delete it; a fresh ledger is created on the next start."
        )

    applied = []
    for script in scripts(directory):
        if script.version <= current:
            continue
        sql = script.path.read_text(encoding="utf-8-sig")
        try:
            with db.transaction() as conn:
                for statement in _statements(sql):
                    conn.execute(statement)
                # PRAGMA takes no parameters; the version is an int we parsed ourselves.
                conn.execute(f"PRAGMA user_version = {script.version:d}")
        except Exception as e:
            raise MigrationError(f"Migration {script.path.name} failed: {e}") from e
        log.info("Applied migration %s", script.path.name)
        applied.append(script.version)
        current = script.version
    return applied


def _statements(sql: str) -> list[str]:
    """Splits a script into statements (``executescript`` would commit our transaction)."""
    statements, buffer = [], ""
    for line in sql.splitlines(keepends=True):
        if line.strip().startswith("--") and not buffer.strip():
            continue
        buffer += line
        if _complete(buffer):
            if buffer.strip().strip(";").strip():
                statements.append(buffer.strip())
            buffer = ""
    if buffer.strip():
        statements.append(buffer.strip())
    return statements


def _complete(buffer: str) -> bool:
    return buffer.rstrip().endswith(";") and sqlite3.complete_statement(buffer)
