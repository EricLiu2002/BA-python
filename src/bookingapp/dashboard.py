"""Monthly dashboard and yearly summary: income, outcome, balance and per-category totals."""

from __future__ import annotations

from datetime import date

from bookingapp import categories
from bookingapp.db import Database, date_from_db, date_to_db
from bookingapp.errors import FieldError, ValidationFailed
from bookingapp.scalars import YearMonth

_TYPE_ORDER = {"COST": 0, "EARNING": 1}


def totals_by_category(db: Database, first: date, last: date) -> list[tuple[int, str, int]]:
    """(category id, type, total) for dates from ``first`` to ``last`` inclusive."""
    with db.read() as conn:
        rows = conn.execute(
            "SELECT category_id, type, SUM(amount_minor) AS total FROM transaction_entry"
            " WHERE entry_date >= ? AND entry_date <= ? GROUP BY category_id, type",
            (date_to_db(first), date_to_db(last)),
        ).fetchall()
    return [(r["category_id"], r["type"], r["total"]) for r in rows]


def _totals_by_date(db: Database, first: date, last: date) -> list[tuple[date, str, int]]:
    with db.read() as conn:
        rows = conn.execute(
            "SELECT entry_date, type, SUM(amount_minor) AS total FROM transaction_entry"
            " WHERE entry_date >= ? AND entry_date <= ? GROUP BY entry_date, type",
            (date_to_db(first), date_to_db(last)),
        ).fetchall()
    return [(date_from_db(r["entry_date"]), r["type"], r["total"]) for r in rows]


def _summarise(db: Database, first: date, last: date) -> dict:
    by_id = categories.by_id(db)
    by_category = [
        {"category": by_id[cid], "type": type_, "totalMinor": total}
        for cid, type_, total in totals_by_category(db, first, last)
    ]
    # Costs first, then largest first, then by name.
    by_category.sort(key=lambda t: (_TYPE_ORDER[t["type"]], -t["totalMinor"], t["category"]["name"]))
    # Overall totals are summed from the groups so they always reconcile with byCategory.
    income = sum(t["totalMinor"] for t in by_category if t["type"] == "EARNING")
    outcome = sum(t["totalMinor"] for t in by_category if t["type"] == "COST")
    return {
        "totalIncomeMinor": income,
        "totalOutcomeMinor": outcome,
        "balanceMinor": income - outcome,
        "byCategory": by_category,
    }


def for_month(db: Database, month: YearMonth) -> dict:
    return {"month": month, **_summarise(db, month.first_day(), month.last_day())}


def for_year(db: Database, year: int) -> dict:
    """Totals for 1 January to 31 December. The year must be between 1 and 9999."""
    if year < 1:
        raise ValidationFailed([FieldError("year", "must be greater than or equal to 1")])
    if year > 9999:
        raise ValidationFailed([FieldError("year", "must be less than or equal to 9999")])
    first, last = date(year, 1, 1), date(year, 12, 31)
    return {
        "year": year,
        **_summarise(db, first, last),
        "byMonth": _by_month(year, _totals_by_date(db, first, last)),
    }


def _by_month(year: int, rows: list[tuple[date, str, int]]) -> list[dict]:
    """Twelve months, January to December; months without rows are all zeros."""
    income, outcome = [0] * 12, [0] * 12
    for day, type_, total in rows:
        if type_ == "EARNING":
            income[day.month - 1] += total
        else:
            outcome[day.month - 1] += total
    return [
        {
            "month": YearMonth(year, m + 1),
            "totalIncomeMinor": income[m],
            "totalOutcomeMinor": outcome[m],
            "balanceMinor": income[m] - outcome[m],
        }
        for m in range(12)
    ]
