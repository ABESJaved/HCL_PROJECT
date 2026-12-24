"""Edge-case unit tests for clean_hr_data.py validation, deduplication, and quarantine auditing."""

from __future__ import annotations

import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

from clean_hr_data import (  # noqa: E402
    _parse_int_amount,
    clean_dataset,
    compute_quarantine_payroll_impact,
    resolve_duplicate_group,
)
from exceptions import SchemaValidationError  # noqa: E402
from hr_config import REQUIRED_RAW_COLUMNS  # noqa: E402
from io_utils import load_csv_rows, write_csv_rows  # noqa: E402


def _make_raw_row(**overrides: str) -> dict[str, str]:
    base = {
        "employee_id": "EMP-9001",
        "full_name": "Alex Morgan",
        "department_name": "Human Resources",
        "job_title": "HR Coordinator",
        "job_level": "Junior",
        "education_level": "Bachelor's",
        "employment_type": "Full-Time",
        "location": "Main Campus",
        "hire_date": "2025-05-01",
        "base_salary": "65000",
        "bonus": "2000",
        "record_updated_at": "2025-05-01T09:00:00",
    }
    base.update(overrides)
    return base


class CleaningEdgeCaseTests(unittest.TestCase):
    def test_text_exceeding_oracle_width_is_quarantined_before_export(self) -> None:
        row = _make_raw_row(full_name="A" * 121)
        with tempfile.TemporaryDirectory() as td:
            raw = Path(td) / "raw.csv"
            out = Path(td) / "out"
            write_csv_rows(raw, [row], REQUIRED_RAW_COLUMNS)

            summary = clean_dataset(raw, out)

            self.assertEqual(summary.clean_row_count, 0)
            self.assertEqual(summary.overlength_text_rows_quarantined, 1)
            quarantine = load_csv_rows(out / "data_quality_quarantine.csv")
            self.assertEqual(quarantine[0]["issue_code"], "TEXT_TOO_LONG")
            self.assertIn("full_name has 121 characters", quarantine[0]["resolution_note"])
            dq_issues = {r["issue"] for r in load_csv_rows(out / "data_quality_log.csv")}
            self.assertIn("TEXT_TOO_LONG", dq_issues)

    def test_compensation_parser_rejects_fractional_and_non_finite_values(self) -> None:
        self.assertEqual(_parse_int_amount("65000.00"), 65000)
        for value in ("65000.99", "NaN", "Infinity", "not-a-number"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                _parse_int_amount(value)

    def test_missing_raw_columns_raises_schema_error(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            raw = Path(td) / "bad.csv"
            write_csv_rows(raw, [{"employee_id": "EMP-1"}], ["employee_id"])
            with self.assertRaises(SchemaValidationError):
                clean_dataset(raw, Path(td) / "out")

    def test_malformed_unknown_dept_invalid_domain_and_comp_quarantined(self) -> None:
        rows = [
            _make_raw_row(employee_id="EMP-9001"),  # valid
            _make_raw_row(employee_id="EMP-9002", base_salary="not-a-number"),  # malformed
            _make_raw_row(employee_id="EMP-9003", hire_date="2025-99-99"),  # malformed
            _make_raw_row(employee_id="EMP-9004", department_name="Mars Colony"),  # unknown dept
            _make_raw_row(employee_id="EMP-9005", job_level="Executive"),  # invalid domain
            _make_raw_row(employee_id="EMP-9006", employment_type="Intern"),  # invalid domain
            _make_raw_row(employee_id="EMP-9007", base_salary="0"),  # invalid comp
            _make_raw_row(employee_id="EMP-9008", bonus="-500"),  # invalid comp
            _make_raw_row(employee_id="EMP-9009", hire_date="2027-02-01"),  # future hire
            _make_raw_row(employee_id="   "),  # blank employee_id -> malformed
        ]
        with tempfile.TemporaryDirectory() as td:
            raw = Path(td) / "raw.csv"
            out = Path(td) / "out"
            write_csv_rows(raw, rows, REQUIRED_RAW_COLUMNS)
            summary = clean_dataset(raw, out, as_of_date=date(2026, 12, 15))

            self.assertEqual(summary.raw_row_count, 10)
            self.assertEqual(summary.clean_row_count, 1)
            self.assertEqual(summary.quarantined_row_count, 9)
            self.assertEqual(summary.malformed_rows_quarantined, 3)
            self.assertEqual(summary.unknown_departments_quarantined, 1)
            self.assertEqual(summary.invalid_domain_rows_quarantined, 2)
            self.assertEqual(summary.invalid_compensation_quarantined, 2)
            self.assertEqual(summary.future_hires_quarantined, 1)

            # Confirm header is emitted for clean CSV and DQ log includes dynamic rules
            clean = load_csv_rows(out / "hr_salaries_clean.csv")
            self.assertEqual(len(clean), 1)
            self.assertEqual(clean[0]["employee_id"], "EMP-9001")

            dq_issues = {r["issue"] for r in load_csv_rows(out / "data_quality_log.csv")}
            self.assertIn("MALFORMED_RECORD", dq_issues)
            self.assertIn("UNKNOWN_DEPARTMENT", dq_issues)
            self.assertIn("INVALID_DOMAIN_VALUE", dq_issues)

    def test_empty_clean_output_still_writes_headers(self) -> None:
        rows = [_make_raw_row(employee_id="EMP-9010", hire_date="2027-03-01")]
        with tempfile.TemporaryDirectory() as td:
            raw = Path(td) / "raw.csv"
            out = Path(td) / "out"
            write_csv_rows(raw, rows, REQUIRED_RAW_COLUMNS)
            summary = clean_dataset(raw, out, as_of_date=date(2026, 12, 15))
            self.assertEqual(summary.clean_row_count, 0)
            self.assertEqual(summary.quarantined_row_count, 1)
            self.assertEqual(load_csv_rows(out / "hr_salaries_clean.csv"), [])
            self.assertEqual(load_csv_rows(out / "fact_employee_compensation.csv"), [])

    def test_resolve_duplicate_group_exact_and_conflicting_and_tiebreak(self) -> None:
        exact_a = _make_raw_row(employee_id="EMP-1")
        exact_b = _make_raw_row(employee_id="EMP-1")
        winner, losers, exact_c, conflict_c = resolve_duplicate_group([exact_a, exact_b])
        self.assertEqual(winner["employee_id"], "EMP-1")
        self.assertEqual(len(losers), 1)
        self.assertEqual((exact_c, conflict_c), (1, 0))

        # Same timestamp, different salary -> higher salary wins deterministically
        tie_low = _make_raw_row(employee_id="EMP-2", base_salary="70000")
        tie_high = _make_raw_row(employee_id="EMP-2", base_salary="76000")
        winner, losers, exact_c, conflict_c = resolve_duplicate_group([tie_low, tie_high])
        self.assertEqual(winner["base_salary"], "76000")
        self.assertEqual(losers[0]["base_salary"], "70000")
        self.assertEqual((exact_c, conflict_c), (0, 1))

    def test_duplicate_resolution_compares_mixed_timezone_timestamps(self) -> None:
        offset_earlier = _make_raw_row(
            employee_id="EMP-TZ", record_updated_at="2026-11-01T10:00:00+02:00", base_salary="70000"
        )
        naive_later = _make_raw_row(
            employee_id="EMP-TZ", record_updated_at="2026-11-01T08:30:00", base_salary="72000"
        )
        winner, losers, exact_count, conflict_count = resolve_duplicate_group([offset_earlier, naive_later])
        self.assertEqual(winner["base_salary"], "72000")
        self.assertEqual(losers[0]["base_salary"], "70000")
        self.assertEqual((exact_count, conflict_count), (0, 1))

    def test_quarantine_payroll_impact_on_real_dataset(self) -> None:
        q_rows = load_csv_rows(PROJECT_ROOT / "data" / "processed" / "data_quality_quarantine.csv")
        impact = compute_quarantine_payroll_impact(q_rows)
        self.assertEqual(impact["exact_dup_payroll"], 367000)
        self.assertEqual(impact["future_hire_payroll"], 533000)
        self.assertEqual(impact["stale_salary_delta"], 30000)
        self.assertEqual(impact["total_quarantined_rows"], 16)


if __name__ == "__main__":
    unittest.main()
