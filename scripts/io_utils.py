"""Reusable CSV, JSON, and schema-validation I/O helpers."""

from __future__ import annotations

import csv
import json
import os
import tempfile
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

from exceptions import SchemaValidationError


def _reject_json_constant(token: str) -> None:
    raise ValueError(f"non-standard numeric constant {token!r}")


def _unique_json_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate object key {key!r}")
        result[key] = value
    return result


def load_csv_rows(path: Path, required_columns: Sequence[str] | None = None) -> list[dict[str, str]]:
    """Read a UTF-8 CSV file into a list of dicts and optionally validate required headers."""
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")

    with path.open("r", newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh, strict=True)
        fieldnames = reader.fieldnames or []
        if not fieldnames or any(not name.strip() for name in fieldnames):
            raise SchemaValidationError(f"CSV file has a missing or blank header in {path}")
        if len(fieldnames) != len(set(fieldnames)):
            raise SchemaValidationError(f"CSV file has duplicate column names in {path}")
        if required_columns is not None:
            validate_required_columns(fieldnames, required_columns, context=str(path))
        rows: list[dict[str, str]] = []
        try:
            for row in reader:
                if None in row or any(value is None for value in row.values()):
                    raise SchemaValidationError(
                        f"CSV row {reader.line_num} has a different number of fields than its header in {path}"
                    )
                rows.append(row)
        except csv.Error as exc:
            raise SchemaValidationError(f"Unable to parse CSV row {reader.line_num} in {path}: {exc}") from exc
        return rows


def validate_required_columns(
    actual_columns: Sequence[str],
    required_columns: Sequence[str],
    context: str = "dataset",
) -> None:
    """Raise SchemaValidationError if any required columns are missing."""
    actual_set = set(actual_columns)
    missing = [col for col in required_columns if col not in actual_set]
    if missing:
        raise SchemaValidationError(
            f"Missing required column(s) in {context}: {', '.join(missing)}"
        )


def write_csv_rows(
    path: Path,
    rows: Iterable[Mapping[str, Any]],
    fieldnames: Sequence[str],
) -> int:
    """Atomically write UTF-8 CSV rows with explicit header order; return row count."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", newline="", encoding="utf-8", dir=path.parent,
            prefix=f".{path.name}.", suffix=".tmp", delete=False,
        ) as fh:
            temp_path = Path(fh.name)
            writer = csv.DictWriter(fh, fieldnames=fieldnames)
            writer.writeheader()
            count = 0
            for row in rows:
                writer.writerow(row)
                count += 1
        os.replace(temp_path, path)
        return count
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)


def load_json(path: Path) -> Any:
    """Read and parse a UTF-8 JSON file, accepting an optional byte-order mark."""
    if not path.exists():
        raise FileNotFoundError(f"JSON file not found: {path}")
    content = path.read_text(encoding="utf-8-sig")
    try:
        return json.loads(
            content,
            parse_constant=_reject_json_constant,
            object_pairs_hook=_unique_json_object,
        )
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON in {path} at line {exc.lineno}, column {exc.colno}: {exc.msg}") from exc
    except ValueError as exc:
        raise ValueError(f"Invalid JSON in {path}: {exc}") from exc


def write_json(path: Path, payload: Any, indent: int = 2) -> Path:
    """Atomically serialize formatted UTF-8 JSON with a trailing newline."""
    path.parent.mkdir(parents=True, exist_ok=True)
    content = json.dumps(payload, indent=indent, allow_nan=False) + "\n"
    temp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent,
            prefix=f".{path.name}.", suffix=".tmp", delete=False,
        ) as fh:
            temp_path = Path(fh.name)
            fh.write(content)
        os.replace(temp_path, path)
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)
    return path
