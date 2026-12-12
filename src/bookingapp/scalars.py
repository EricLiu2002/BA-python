"""The schema's custom scalars: ``Long``, ``Date``, ``DateTime`` and ``YearMonth``."""

from __future__ import annotations

import calendar
import re
from dataclasses import dataclass
from datetime import UTC, date, datetime

from ariadne import ScalarType
from graphql import IntValueNode, StringValueNode

# --- YearMonth -------------------------------------------------------------------------------

_YEAR_MONTH = re.compile(r"\d{4}-\d{2}")


@dataclass(frozen=True, order=True)
class YearMonth:
    """A calendar month, e.g. ``2026-10``."""

    year: int
    month: int

    @classmethod
    def parse(cls, text: str) -> YearMonth:
        error = f"Invalid YearMonth value '{text}'; expected YYYY-MM"
        if not _YEAR_MONTH.fullmatch(text):
            raise ValueError(error)
        year, month = int(text[:4]), int(text[5:])
        if not 1 <= month <= 12 or year < 1:
            raise ValueError(error)
        return cls(year, month)

    def plus_months(self, months: int) -> YearMonth:
        index = self.year * 12 + (self.month - 1) + months
        return YearMonth(index // 12, index % 12 + 1)

    def first_day(self) -> date:
        return date(self.year, self.month, 1)

    def last_day(self) -> date:
        return date(self.year, self.month, calendar.monthrange(self.year, self.month)[1])

    def __str__(self) -> str:
        return f"{self.year:04d}-{self.month:02d}"


year_month = ScalarType("YearMonth")


@year_month.serializer
def _serialize_year_month(value: YearMonth) -> str:
    return str(value)


@year_month.value_parser
def _parse_year_month(value: object) -> YearMonth:
    if not isinstance(value, str):
        raise ValueError("Invalid YearMonth value; expected a string in the format YYYY-MM")
    return YearMonth.parse(value)


@year_month.literal_parser
def _parse_year_month_literal(node, variables=None) -> YearMonth:
    if not isinstance(node, StringValueNode):
        raise ValueError("Invalid YearMonth value; expected a string in the format YYYY-MM")
    return YearMonth.parse(node.value)


# --- Long: a signed 64-bit integer (money in minor units) ------------------------------------

LONG_MIN, LONG_MAX = -(2**63), 2**63 - 1

long_scalar = ScalarType("Long")


def _to_long(value: object) -> int:
    if isinstance(value, bool):
        raise ValueError(f"Expected a Long but got '{value}'")
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    if isinstance(value, str):
        try:
            value = int(value)
        except ValueError:
            raise ValueError(f"Expected a value that can be converted to type 'Long' but was '{value}'") from None
    if not isinstance(value, int):
        raise ValueError(f"Expected a value that can be converted to type 'Long' but was '{value}'")
    if not LONG_MIN <= value <= LONG_MAX:
        raise ValueError(f"Expected value to be in the Long range but it was '{value}'")
    return value


long_scalar.set_serializer(_to_long)
long_scalar.set_value_parser(_to_long)


@long_scalar.literal_parser
def _parse_long_literal(node, variables=None) -> int:
    if isinstance(node, (IntValueNode, StringValueNode)):
        return _to_long(node.value)
    raise ValueError("Expected AST type 'IntValue' or 'StringValue'")


# --- Date: ISO calendar date ------------------------------------------------------------------

_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")

date_scalar = ScalarType("Date")


def _parse_date(text: object) -> date:
    if isinstance(text, str) and _DATE.fullmatch(text):
        try:
            return date.fromisoformat(text)
        except ValueError:
            pass
    raise ValueError(f"Invalid RFC3339 full date value : '{text}'.")


@date_scalar.serializer
def _serialize_date(value: date) -> str:
    return value.isoformat()


date_scalar.set_value_parser(_parse_date)


@date_scalar.literal_parser
def _parse_date_literal(node, variables=None) -> date:
    if not isinstance(node, StringValueNode):
        raise ValueError("Expected AST type 'StringValue'")
    return _parse_date(node.value)


# --- DateTime: UTC instant, millisecond precision, ``Z`` suffix -------------------------------

datetime_scalar = ScalarType("DateTime")


def format_datetime(value: datetime) -> str:
    value = value.astimezone(UTC)
    return f"{value:%Y-%m-%dT%H:%M:%S}.{value.microsecond // 1000:03d}Z"


@datetime_scalar.serializer
def _serialize_datetime(value: datetime) -> str:
    return format_datetime(value)


@datetime_scalar.value_parser
def _parse_datetime(value: object) -> datetime:
    if isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value)
            if parsed.tzinfo is not None:
                return parsed
        except ValueError:
            pass
    raise ValueError(f"Invalid RFC3339 value : '{value}'.")


SCALARS = [year_month, long_scalar, date_scalar, datetime_scalar]
