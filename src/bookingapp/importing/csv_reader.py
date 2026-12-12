"""Minimal CSV reader for transaction imports.

One separator per file (tab if the first non-blank line has a tab outside quotes, otherwise
comma), RFC 4180 quoting within a line (``""`` is a literal quote), blank lines skipped, a
leading BOM ignored, and CRLF / LF / CR line endings. Fields cannot span lines.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

_LINE_BREAK = re.compile(r"\r\n|\n|\r")


@dataclass(frozen=True)
class Line:
    #: 1-based line number in the file.
    number: int
    fields: list[str]


#: Java's Character.isWhitespace set, which (unlike Python's) excludes non-breaking spaces.
_JAVA_WHITESPACE = "".join(
    c for c in map(chr, range(0x3000 + 1))
    if c.isspace() and c not in "   \u0085"
) + "\u001c\u001d\u001e\u001f"


def strip(text: str) -> str:
    """Java's String.strip."""
    return text.strip(_JAVA_WHITESPACE)


def is_blank(text: str) -> bool:
    """Java's String.isBlank: empty or only whitespace."""
    return not strip(text)


def read(text: str) -> list[Line]:
    if text.startswith("﻿"):
        text = text[1:]
    lines: list[Line] = []
    separator: str | None = None
    for i, raw in enumerate(_LINE_BREAK.split(text)):
        if is_blank(raw):
            continue
        if separator is None:
            separator = "\t" if _has_unquoted_tab(raw) else ","
        lines.append(Line(i + 1, split(raw, separator)))
    return lines


def split(line: str, separator: str) -> list[str]:
    fields: list[str] = []
    field: list[str] = []
    quoted = False
    i = 0
    while i < len(line):
        c = line[i]
        if quoted:
            if c == '"':
                if i + 1 < len(line) and line[i + 1] == '"':
                    field.append('"')
                    i += 1
                else:
                    quoted = False
            else:
                field.append(c)
        elif c == '"' and is_blank("".join(field)):
            # A quote opens a quoted field only at its start (leading spaces allowed).
            field = []
            quoted = True
        elif c == separator:
            fields.append("".join(field))
            field = []
        else:
            field.append(c)
        i += 1
    fields.append("".join(field))
    return fields


def _has_unquoted_tab(line: str) -> bool:
    quoted = False
    for c in line:
        if c == '"':
            quoted = not quoted
        elif c == "\t" and not quoted:
            return True
    return False
