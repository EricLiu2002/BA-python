"""Turns CSV lines (``date, amount, category[, note]``) into rows, collecting every problem per
row instead of stopping at the first one."""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date

from bookingapp.importing import category_aliases
from bookingapp.importing.csv_reader import Line, strip
from bookingapp.transactions import MAX_AMOUNT_MINOR, java_length

MAX_NOTE_LENGTH = 500
_INCOME_PREFIX = "IN - "
# [0-9], not \d: Python's \d also matches non-ASCII digits.
#: Year first: 2026/9/4 or 2026-09-04.
_DATE_YMD = re.compile(r"([0-9]{4})[/-]([0-9]{1,2})[/-]([0-9]{1,2})")
#: US month/day/year: 2/23/2026 or 02-23-2026.
_DATE_MDY = re.compile(r"([0-9]{1,2})[/-]([0-9]{1,2})[/-]([0-9]{4})")
_AMOUNT = re.compile(r"[0-9]+(\.[0-9]{1,2})?")
_TOO_MANY_DECIMALS = re.compile(r"[0-9]+\.[0-9]{3,}")
_DIGIT = re.compile(r"[0-9]")


@dataclass(frozen=True)
class ParsedRow:
    """One data row; fields that could not be parsed are None and explained in ``errors``."""

    line: int
    date: date | None
    amount_minor: int | None
    source_category: str
    category: dict | None
    type: str | None
    note: str | None
    errors: list[str] = field(default_factory=list)

    @property
    def valid(self) -> bool:
        return not self.errors


def _field(fields: list[str], index: int) -> str:
    return strip(fields[index]) if index < len(fields) else ""


def is_header(fields: list[str]) -> bool:
    """A header is a first line whose date and amount fields contain no digits at all
    (e.g. ``日期,金额`` or ``Date,Amount``). A data row with typos still has digits, so it is
    reported as invalid rather than silently skipped."""
    return not _DIGIT.search(_field(fields, 0)) and not _DIGIT.search(_field(fields, 1))


def parse(lines: list[Line], categories: Iterable[dict]) -> list[ParsedRow]:
    """Parses all lines, skipping the first one when it is a header."""
    categories = list(categories)
    return [
        parse_row(line, categories)
        for i, line in enumerate(lines)
        if not (i == 0 and is_header(line.fields))
    ]


def parse_row(line: Line, categories: list[dict]) -> ParsedRow:
    fields = line.fields
    errors: list[str] = []
    if len(fields) < 3:
        errors.append(f"expected at least 3 fields (date, amount, category) but found {len(fields)}")

    raw_date = _field(fields, 0)
    parsed_date = parse_date(raw_date)
    if parsed_date is None and len(fields) >= 1:
        errors.append(f'date: "{raw_date}" is not a valid date (use e.g. 2/23/2026, 2026/2/23 or 2026-02-23)')

    amount_minor, amount_error = parse_amount(_field(fields, 1))
    if amount_error is not None and len(fields) >= 2:
        errors.append(f"amount: {amount_error}")

    source_category = _field(fields, 2)
    category = None
    type_ = None
    if len(fields) >= 3:
        category = category_aliases.resolve(source_category, categories)
        if category is None:
            errors.append(f'category: "{source_category}" is not a known category')
        else:
            type_ = "EARNING" if category["name"].startswith(_INCOME_PREFIX) else "COST"

    note: str | None = _field(fields, 3)
    if note == "":
        note = None
    elif java_length(note) > MAX_NOTE_LENGTH:
        errors.append(f"note: longer than {MAX_NOTE_LENGTH} characters")

    return ParsedRow(line.number, parsed_date, amount_minor, source_category, category, type_, note, errors)


def parse_date(text: str) -> date | None:
    try:
        if m := _DATE_YMD.fullmatch(text):
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        if m := _DATE_MDY.fullmatch(text):
            return date(int(m.group(3)), int(m.group(1)), int(m.group(2)))
    except ValueError:
        pass
    return None


def parse_amount(text: str) -> tuple[int | None, str | None]:
    """The amount in minor units, or an error message."""
    cleaned = text[1:] if text.startswith("$") else text
    cleaned = strip(cleaned.replace(",", ""))
    if not _AMOUNT.fullmatch(cleaned):
        reason = (
            "use at most two decimal places"
            if _TOO_MANY_DECIMALS.fullmatch(cleaned)
            else "must be a positive number, e.g. 27.25 or $1,234.56"
        )
        return None, f'"{text}" {reason}'
    whole, _, fraction = cleaned.partition(".")
    minor = int(whole) * 100 + int(fraction.ljust(2, "0"))
    if minor <= 0:
        return None, f'"{text}" must be greater than 0'
    if minor > MAX_AMOUNT_MINOR:
        return None, f'"{text}" is too large'
    return minor, None
