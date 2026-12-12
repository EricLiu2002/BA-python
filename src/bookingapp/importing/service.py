"""CSV import: preview a file without saving anything, then save chosen rows all-or-nothing."""

from __future__ import annotations

from collections import Counter

from bookingapp import categories, transactions
from bookingapp.db import Database, now_utc
from bookingapp.errors import FieldError, ImportFileError, ValidationFailed
from bookingapp.importing import csv_reader, row_parser
from bookingapp.importing.row_parser import ParsedRow

MAX_ROWS = 5000


def _key(date, amount_minor, category_id, type_) -> tuple:
    return (date, amount_minor, int(category_id), type_)


def preview(db: Database, csv: str) -> dict:
    """Parses, maps and checks the CSV, and flags possible duplicates. Saves nothing."""
    parsed = row_parser.parse(csv_reader.read(csv), categories.by_id(db).values())
    if not parsed:
        raise ImportFileError("The file has no rows to import")
    if len(parsed) > MAX_ROWS:
        raise ImportFileError(f"The file has {len(parsed)} rows; at most {MAX_ROWS} can be imported at once")

    existing = _existing_counts(db, parsed)
    rows, valid, duplicates = [], 0, 0
    for row in parsed:
        duplicate = False
        if row.valid:
            valid += 1
            key = _key(row.date, row.amount_minor, row.category["id"], row.type)
            # Each ledger transaction matches at most one row of the file.
            if existing[key] > 0:
                existing[key] -= 1
                duplicate = True
                duplicates += 1
        rows.append(_to_graphql(row, duplicate))
    return {"rows": rows, "validCount": valid, "invalidCount": len(parsed) - valid, "duplicateCount": duplicates}


def _existing_counts(db: Database, rows: list[ParsedRow]) -> Counter:
    """How many ledger transactions exist per (date, amount, category, type) within the file's date range."""
    dates = [r.date for r in rows if r.valid]
    counts: Counter = Counter()
    if dates:
        for t in transactions.in_range(db, min(dates), max(dates)):
            counts[_key(t["date"], t["amountMinor"], t["categoryId"], t["type"])] += 1
    return counts


def _to_graphql(row: ParsedRow, duplicate: bool) -> dict:
    return {
        "line": row.line,
        "date": row.date,
        "amountMinor": row.amount_minor,
        "sourceCategory": row.source_category,
        "category": row.category,
        "type": row.type,
        "note": row.note,
        "errors": row.errors,
        "possibleDuplicate": duplicate,
    }


def import_all(db: Database, inputs: list[dict]) -> dict:
    """Saves every entry, or nothing if any entry is invalid."""
    errors = []
    if not 1 <= len(inputs) <= MAX_ROWS:
        errors.append(FieldError("input", f"size must be between 1 and {MAX_ROWS}"))
    for i, data in enumerate(inputs):
        errors.extend(transactions.validate_input(data, index=i))
    if errors:
        raise ValidationFailed(errors)

    # Matched as written (so "05" is not category 5), as the earlier backend did.
    known = {c["id"] for c in categories.by_id(db).values()}
    missing = [
        FieldError("categoryId", f"Category '{data['categoryId']}' does not exist", i)
        for i, data in enumerate(inputs)
        if data["categoryId"] not in known
    ]
    if missing:
        raise ValidationFailed(missing)

    now = now_utc()
    with db.transaction() as conn:
        for data in inputs:
            transactions.insert(conn, data, int(data["categoryId"]), now)
    return {"importedCount": len(inputs)}
