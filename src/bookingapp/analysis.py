"""Spending analysis: each main cost group's month against its average over the previous 12 months."""

from __future__ import annotations

from bookingapp import categories
from bookingapp.dashboard import totals_by_category
from bookingapp.db import Database
from bookingapp.scalars import YearMonth

#: The analysed cost groups, in display order.
GROUPS = ("TR", "FO", "HO", "EN", "HE", "CL", "KI")
#: The ``group`` of the entry that covers every cost category.
TOTAL = "Total"
WINDOW_MONTHS = 12
_GROUP_SEPARATOR = " - "


def group_of(name: str) -> str:
    """The text of a category name before the first ``" - "``; the whole name if there is none."""
    head, sep, _ = name.partition(_GROUP_SEPARATOR)
    return head if sep else name


def _analyse(group: str, current_minor: int, window_minor: int) -> dict:
    """Compares a month total with the window total divided by twelve, rounded half up."""
    average = (window_minor + WINDOW_MONTHS // 2) // WINDOW_MONTHS
    return {
        "group": group,
        "currentMonthMinor": current_minor,
        "monthlyAverageMinor": average,
        "differenceMinor": current_minor - average,
        "overAverage": current_minor > average,
    }


def _costs_by_group(rows: list[tuple[int, str, int]], group_by_id: dict[int, str]) -> dict[str, int]:
    """Sums cost rows into the analysed groups; every group is present, rows outside them are dropped."""
    totals = dict.fromkeys(GROUPS, 0)
    for category_id, type_, total in rows:
        group = group_by_id.get(category_id)
        if type_ == "COST" and group in totals:
            totals[group] += total
    return totals


def _all_costs(rows: list[tuple[int, str, int]]) -> int:
    return sum(total for _, type_, total in rows if type_ == "COST")


def for_month(db: Database, month: YearMonth) -> dict:
    average_from = month.plus_months(-WINDOW_MONTHS)
    average_to = month.plus_months(-1)
    current_rows = totals_by_category(db, month.first_day(), month.last_day())
    window_rows = totals_by_category(db, average_from.first_day(), average_to.last_day())

    group_by_id = {cid: group_of(c["name"]) for cid, c in categories.by_id(db).items()}
    current = _costs_by_group(current_rows, group_by_id)
    window = _costs_by_group(window_rows, group_by_id)
    return {
        "month": month,
        "averageFrom": average_from,
        "averageTo": average_to,
        "groups": [_analyse(g, current[g], window[g]) for g in GROUPS],
        # All costs, including categories outside the seven groups; rounded from its own sum.
        "total": _analyse(TOTAL, _all_costs(current_rows), _all_costs(window_rows)),
    }
