"""Protect spreadsheet downloads from formula execution in text fields."""

from __future__ import annotations


def spreadsheet_safe_cell(value: object) -> object:
    """Prefix formula-like text with an apostrophe while preserving other values."""
    if not isinstance(value, str):
        return value

    if value.lstrip(" \t\r\n").startswith(("=", "+", "-", "@")):
        return "'" + value
    return value
