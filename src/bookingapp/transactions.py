"""Transactions: list a month, fetch one, create, update and delete."""

from __future__ import annotations

from datetime import date, datetime

from bookingapp import categories
from bookingapp.db import Database, date_from_db, date_to_db, now_utc, timestamp_from_db, timestamp_to_db
from bookingapp.errors import FieldError, TransactionNotFound, UnknownCategory, ValidationFailed
from bookingapp.scalars import YearMonth

#: JavaScript's Number.MAX_SAFE_INTEGER, so the UI can hold every amount exactly.
MAX_AMOUNT_MINOR = 9_007_199_254_740_991
MAX_NOTE_LENGTH = 500

_COLUMNS = "id, type, amount_minor, entry_date, category_id, note, created_at, updated_at"
_NEWEST_FIRST = "ORDER BY entry_date DESC, created_at DESC, id DESC"


def java_length(text: str) -> int:
    """Length in UTF-16 code units, as the UI (JavaScript) and the earlier backend count it."""
    return len(text.encode("utf-16-le")) // 2


def validate_input(data: dict, index: int | None = None) -> list[FieldError]:
    """The checks the earlier backend ran on TransactionInput, with the same messages."""
    errors = []
    amount = data["amountMinor"]
    if amount <= 0:
        errors.append(FieldError("amountMinor", "must be greater than 0", index))
    elif amount > MAX_AMOUNT_MINOR:
        errors.append(FieldError("amountMinor", f"must be less than or equal to {MAX_AMOUNT_MINOR}", index))
    note = data.get("note")
    if note is not None and java_length(note) > MAX_NOTE_LENGTH:
        errors.append(FieldError("note", f"size must be between 0 and {MAX_NOTE_LENGTH}", index))
    return errors


def normalise_note(note: str | None) -> str | None:
    return None if note is None or not note.strip() else note


def to_graphql(row) -> dict:
    """A transaction as the schema's Transaction type; ``category`` is resolved separately."""
    return {
        "id": str(row["id"]),
        "type": row["type"],
        "amountMinor": row["amount_minor"],
        "date": date_from_db(row["entry_date"]),
        "categoryId": row["category_id"],
        "note": row["note"],
        "createdAt": timestamp_from_db(row["created_at"]),
        "updatedAt": timestamp_from_db(row["updated_at"]),
    }


def in_range(db: Database, first: date, last: date, type_: str | None = None) -> list[dict]:
    """Transactions dated ``first`` to ``last`` inclusive, newest first, optionally of one type."""
    sql = f"SELECT {_COLUMNS} FROM transaction_entry WHERE entry_date >= ? AND entry_date <= ?"
    params: list = [date_to_db(first), date_to_db(last)]
    if type_ is not None:
        sql += " AND type = ?"
        params.append(type_)
    with db.read() as conn:
        return [to_graphql(r) for r in conn.execute(f"{sql} {_NEWEST_FIRST}", params)]


def list_month(db: Database, month: YearMonth, type_: str | None) -> list[dict]:
    return in_range(db, month.first_day(), month.last_day(), type_)


def get(db: Database, transaction_id: str) -> dict | None:
    numeric = categories.parse_id(transaction_id)
    if numeric is None:
        return None
    with db.read() as conn:
        row = conn.execute(f"SELECT {_COLUMNS} FROM transaction_entry WHERE id = ?", (numeric,)).fetchone()
    return None if row is None else to_graphql(row)


def _require_category(db: Database, category_id: str) -> int:
    category = categories.find(db, category_id)
    if category is None:
        raise UnknownCategory(category_id)
    return int(category["id"])


def insert(conn, data: dict, category_id: int, now: datetime) -> int:
    stamp = timestamp_to_db(now)
    cursor = conn.execute(
        "INSERT INTO transaction_entry (type, amount_minor, entry_date, category_id, note, created_at, updated_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?)",
        (data["type"], data["amountMinor"], date_to_db(data["date"]), category_id,
         normalise_note(data.get("note")), stamp, stamp),
    )
    return cursor.lastrowid


def create(db: Database, data: dict) -> dict:
    errors = validate_input(data)
    if errors:
        raise ValidationFailed(errors)
    with db.transaction() as conn:
        category_id = _require_category(db, data["categoryId"])
        new_id = insert(conn, data, category_id, now_utc())
    return get(db, str(new_id))


def update(db: Database, transaction_id: str, data: dict) -> dict:
    errors = validate_input(data)
    if errors:
        raise ValidationFailed(errors)
    with db.transaction() as conn:
        existing = get(db, transaction_id)
        if existing is None:
            raise TransactionNotFound(transaction_id)
        category_id = _require_category(db, data["categoryId"])
        values = (data["type"], data["amountMinor"], data["date"], category_id, normalise_note(data.get("note")))
        current = (existing["type"], existing["amountMinor"], existing["date"], existing["categoryId"], existing["note"])
        # Like the earlier backend, an update that changes nothing leaves updatedAt alone.
        if values != current:
            conn.execute(
                "UPDATE transaction_entry SET type = ?, amount_minor = ?, entry_date = ?, category_id = ?, note = ?,"
                " updated_at = ? WHERE id = ?",
                (values[0], values[1], date_to_db(values[2]), values[3], values[4],
                 timestamp_to_db(now_utc()), int(existing["id"])),
            )
    return get(db, transaction_id)


def delete(db: Database, transaction_id: str) -> bool:
    numeric = categories.parse_id(transaction_id)
    if numeric is None:
        return False
    with db.transaction() as conn:
        return conn.execute("DELETE FROM transaction_entry WHERE id = ?", (numeric,)).rowcount > 0
