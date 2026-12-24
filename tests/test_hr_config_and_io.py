"""Unit tests for shared config, normalization helpers, and CSV/JSON I/O utilities."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

from exceptions import SchemaValidationError  # noqa: E402
from hr_config import (  # noqa: E402
    CANONICAL_DEPARTMENT_NAMES,
    REQUIRED_RAW_COLUMNS,
    assign_salary_band,
    format_currency,
    lookup_department_metadata,
    normalize_department,
    normalize_education,
    normalize_employee_id,
    normalize_whitespace,
)
from io_utils import (  # noqa: E402
    load_csv_rows,
    load_json,
    validate_required_columns,
    write_csv_rows,
    write_json,
)
from clean_hr_data import CANONICAL_DEPARTMENT_NAMES as CLEANER_DEPARTMENT_NAMES  # noqa: E402


class HrConfigAndIoTests(unittest.TestCase):
    def test_cleaner_reuses_canonical_department_metadata(self) -> None:
        self.assertIs(CLEANER_DEPARTMENT_NAMES, CANONICAL_DEPARTMENT_NAMES)

    def test_normalize_whitespace_collapses_internal_and_outer_spaces(self) -> None:
        self.assertEqual(normalize_whitespace("  Senior   BI\t Engineer  "), "Senior BI Engineer")
        self.assertEqual(normalize_whitespace("   "), "")

    def test_normalize_employee_id(self) -> None:
        self.assertEqual(normalize_employee_id("  emp-1001 "), "EMP-1001")

    def test_normalize_education_imputes_blank_to_unspecified(self) -> None:
        self.assertEqual(normalize_education(""), ("Unspecified", True))
        self.assertEqual(normalize_education("   "), ("Unspecified", True))
        self.assertEqual(normalize_education("  PhD "), ("PhD", False))

    def test_normalize_department_canonical_and_unknown(self) -> None:
        self.assertEqual(normalize_department("  FINANCE & GRANTS  "), ("Finance & Grants", True))
        self.assertEqual(normalize_department("Human Resources"), ("Human Resources", False))
        self.assertEqual(normalize_department("  data platform "), ("Data Platform", True))

    def test_lookup_department_metadata(self) -> None:
        self.assertEqual(lookup_department_metadata("  academic   instruction "), (1, "DEPT-101", "Academic"))
        self.assertIsNone(lookup_department_metadata("Nonexistent Department"))

    def test_assign_salary_band_boundaries_and_negative_guard(self) -> None:
        self.assertEqual(assign_salary_band(0)[0], 1)
        self.assertEqual(assign_salary_band(59999)[0], 1)
        self.assertEqual(assign_salary_band(60000)[0], 2)
        self.assertEqual(assign_salary_band(84999)[0], 2)
        self.assertEqual(assign_salary_band(85000)[0], 3)
        self.assertEqual(assign_salary_band(109999)[0], 3)
        self.assertEqual(assign_salary_band(110000)[0], 4)
        self.assertEqual(assign_salary_band(134999)[0], 4)
        self.assertEqual(assign_salary_band(135000)[0], 5)
        self.assertEqual(assign_salary_band(999999)[0], 5)
        with self.assertRaises(ValueError):
            assign_salary_band(-1)

    def test_format_currency(self) -> None:
        self.assertEqual(format_currency(88430), "$88,430")
        self.assertEqual(format_currency(88430.5, decimals=2), "$88,430.50")

    def test_csv_roundtrip_and_missing_column_error(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "sample.csv"
            rows = [{"a": "1", "b": "hello, world"}]
            written = write_csv_rows(path, rows, ["a", "b"])
            self.assertEqual(written, 1)
            self.assertEqual(load_csv_rows(path, required_columns=["a", "b"]), rows)
            with self.assertRaises(SchemaValidationError):
                load_csv_rows(path, required_columns=["a", "b", "c"])
            with self.assertRaises(FileNotFoundError):
                load_csv_rows(Path(td) / "missing.csv")

    def test_csv_reader_accepts_utf8_bom(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "bom.csv"
            path.write_text("\ufeffemployee_id,name\nEMP-1,Ada\n", encoding="utf-8")
            self.assertEqual(load_csv_rows(path), [{"employee_id": "EMP-1", "name": "Ada"}])

    def test_csv_reader_rejects_duplicate_headers_and_ragged_rows(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "invalid.csv"
            path.write_text("id,id\n1,2\n", encoding="utf-8")
            with self.assertRaisesRegex(SchemaValidationError, "duplicate column"):
                load_csv_rows(path)

            path.write_text("id,name\n1\n", encoding="utf-8")
            with self.assertRaisesRegex(SchemaValidationError, "different number of fields"):
                load_csv_rows(path)

            path.write_text("id,,name\n1,x,Ada\n", encoding="utf-8")
            with self.assertRaisesRegex(SchemaValidationError, "blank header"):
                load_csv_rows(path)

            path.write_text('id,name\n1,"Ada\n', encoding="utf-8")
            with self.assertRaisesRegex(SchemaValidationError, "Unable to parse CSV row"):
                load_csv_rows(path)

    def test_validate_required_columns_against_raw_schema(self) -> None:
        validate_required_columns(list(REQUIRED_RAW_COLUMNS), REQUIRED_RAW_COLUMNS)
        with self.assertRaises(SchemaValidationError):
            validate_required_columns(list(REQUIRED_RAW_COLUMNS[:-1]), REQUIRED_RAW_COLUMNS, context="raw.csv")

    def test_json_roundtrip_and_missing_file(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "nested" / "payload.json"
            payload = {"status": "ok", "count": 200}
            write_json(path, payload)
            self.assertEqual(load_json(path), payload)
            with self.assertRaises(FileNotFoundError):
                load_json(Path(td) / "nope.json")

    def test_json_reader_accepts_bom_and_reports_invalid_file_path(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "payload.json"
            path.write_text('\ufeff{"count": 3}', encoding="utf-8")
            self.assertEqual(load_json(path), {"count": 3})

            path.write_text('{"count": }', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "payload.json.*line 1, column"):
                load_json(path)

            path.write_text('{"count": 1, "count": 2}', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "duplicate object key 'count'"):
                load_json(path)

            path.write_text('{"count": NaN}', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "non-standard numeric constant 'NaN'"):
                load_json(path)

    def test_failed_csv_write_preserves_previous_file(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "stable.csv"
            path.write_text("previous,content\n", encoding="utf-8")

            def incomplete_rows():
                yield {"id": "1"}
                raise RuntimeError("source interrupted")

            with self.assertRaisesRegex(RuntimeError, "source interrupted"):
                write_csv_rows(path, incomplete_rows(), ["id"])
            self.assertEqual(path.read_text(encoding="utf-8"), "previous,content\n")
            self.assertEqual(list(Path(td).glob("*.tmp")), [])

    def test_failed_json_serialization_preserves_previous_file(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "stable.json"
            path.write_text('{"previous": true}\n', encoding="utf-8")
            with self.assertRaises(TypeError):
                write_json(path, {"unsupported": {1, 2}})
            self.assertEqual(path.read_text(encoding="utf-8"), '{"previous": true}\n')
            with self.assertRaises(ValueError):
                write_json(path, {"unsupported": float("nan")})
            self.assertEqual(path.read_text(encoding="utf-8"), '{"previous": true}\n')


if __name__ == "__main__":
    unittest.main()
