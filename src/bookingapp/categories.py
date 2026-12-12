"""Categories: read-only, seeded by the V2 migration."""

from __future__ import annotations

import re

from bookingapp.db import Database

_ID = re.compile(r"[+-]?[0-9]+")


def to_graphql(row) -> dict:
    return {"id": str(row["id"]), "name": row["name"]}


def all_by_name(db: Database) -> list[dict]:
    with db.read() as conn:
        return [to_graphql(r) for r in conn.execute("SELECT id, name FROM category ORDER BY name")]


def by_id(db: Database) -> dict[int, dict]:
    """Every category keyed by id; one query serves a whole result list."""
    with db.read() as conn:
        return {r["id"]: to_graphql(r) for r in conn.execute("SELECT id, name FROM category")}


def parse_id(text: object) -> int | None:
    """An id as sent by the client, or None when it is not a 64-bit number."""
    text = str(text)
    # Stricter than int(): no surrounding spaces or underscores, like Java's Long.parseLong.
    if not _ID.fullmatch(text):
        return None
    value = int(text)
    return value if -(2**63) <= value < 2**63 else None


def find(db: Database, category_id: str) -> dict | None:
    numeric = parse_id(category_id)
    if numeric is None:
        return None
    with db.read() as conn:
        row = conn.execute("SELECT id, name FROM category WHERE id = ?", (numeric,)).fetchone()
    return None if row is None else to_graphql(row)
