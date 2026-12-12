"""Domain errors, and how they appear in GraphQL responses.

The shape matches what the UI reads: ``extensions.classification`` (``BAD_REQUEST``,
``NOT_FOUND``, ...), and for input problems ``extensions.field`` (plus ``extensions.index``
for an entry of a list argument), with messages such as ``amountMinor: must be greater than 0``.
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass

from graphql import GraphQLError, GraphQLSyntaxError

log = logging.getLogger(__name__)

BAD_REQUEST = "BAD_REQUEST"
NOT_FOUND = "NOT_FOUND"
INTERNAL_ERROR = "INTERNAL_ERROR"
#: Key under which format_error returns several errors for one failure; see expand_errors.
MULTIPLE = "__multiple__"


@dataclass(frozen=True)
class FieldError:
    field: str
    message: str
    #: 0-based position of the failing entry in a list argument, if any.
    index: int | None = None


class ValidationFailed(Exception):
    """One or more input values are invalid; nothing was changed."""

    def __init__(self, errors: list[FieldError]) -> None:
        super().__init__(f"{len(errors)} invalid values")
        self.errors = list(errors)


class UnknownCategory(Exception):
    def __init__(self, category_id: str) -> None:
        super().__init__(f"Category '{category_id}' does not exist")


class TransactionNotFound(Exception):
    def __init__(self, transaction_id: str) -> None:
        super().__init__(f"Transaction '{transaction_id}' does not exist")


class ImportFileError(Exception):
    """The CSV as a whole cannot be previewed (no rows, or too many)."""


def _with(error: GraphQLError, message: str, extensions: dict) -> dict:
    formatted = dict(error.formatted)
    formatted["message"] = message
    formatted["extensions"] = extensions
    return formatted


def _field_error(error: GraphQLError, fe: FieldError) -> dict:
    if fe.index is None:
        return _with(error, f"{fe.field}: {fe.message}", {"field": fe.field, "classification": BAD_REQUEST})
    return _with(
        error,
        f"entry {fe.index}, {fe.field}: {fe.message}",
        {"index": fe.index, "field": fe.field, "classification": BAD_REQUEST},
    )


def format_error(error: GraphQLError, debug: bool = False) -> dict:
    """Ariadne error formatter. Several errors for one failure come back under MULTIPLE."""
    original = error.original_error
    if error.path is None:
        # Problems with the request itself: syntax, validation, variable values.
        classification = "InvalidSyntax" if isinstance(error, GraphQLSyntaxError) else "ValidationError"
        formatted = dict(error.formatted)
        formatted["extensions"] = {**formatted.get("extensions", {}), "classification": classification}
        return formatted
    if isinstance(original, ValidationFailed):
        return {MULTIPLE: [_field_error(error, fe) for fe in original.errors]}
    if isinstance(original, UnknownCategory):
        return _field_error(error, FieldError("categoryId", str(original)))
    if isinstance(original, ImportFileError):
        return _with(error, str(original), {"classification": BAD_REQUEST})
    if isinstance(original, TransactionNotFound):
        return _with(error, str(original), {"classification": NOT_FOUND})
    if original is None or isinstance(original, GraphQLError):
        return dict(error.formatted)
    # Anything else is a bug: log it, and don't leak details to the client.
    reference = uuid.uuid4()
    log.error("Unexpected error while resolving %s (reference %s)", error.path, reference, exc_info=original)
    return _with(error, f"INTERNAL_ERROR for {reference}", {"classification": INTERNAL_ERROR})


def expand_errors(result: dict) -> dict:
    """Flattens the MULTIPLE entries format_error produced into the response's error list."""
    errors = result.get("errors")
    if errors:
        flat = []
        for e in errors:
            flat.extend(e[MULTIPLE] if MULTIPLE in e else [e])
        result["errors"] = flat
    return result
