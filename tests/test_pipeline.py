"""Automated end-to-end tests for the HR & Education Salary & Hiring Trends pipeline."""

from __future__ import annotations

import csv
import json
import sys
import unittest
from datetime import date
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

from clean_hr_data import assign_salary_band, normalize_department  # noqa: E402
from verify_calculations import verify_all  # noqa: E402


class PipelineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.processed_dir = PROJECT_ROOT / "data" / "processed"
        cls.raw_path = PROJECT_ROOT / "data" / "raw" / "hr_education_salaries_raw.csv"
        cls.metrics = verify_all(cls.processed_dir)

        with (cls.processed_dir / "hr_salaries_clean.csv").open("r", newline="", encoding="utf-8") as fh:
            cls.clean_rows = list(csv.DictReader(fh))

        with (cls.processed_dir / "data_quality_quarantine.csv").open("r", newline="", encoding="utf-8") as fh:
            cls.quarantine_rows = list(csv.DictReader(fh))

    def test_row_counts_and_uniqueness(self) -> None:
        self.assertEqual(len(self.clean_rows), 200)
        self.assertEqual(len(self.quarantine_rows), 16)
        emp_ids = [r["employee_id"] for r in self.clean_rows]
        self.assertEqual(len(emp_ids), len(set(emp_ids)), "Clean dataset must have unique employee_id values")

    def test_conflicting_duplicate_resolution_keeps_latest(self) -> None:
        emp_1012 = next(r for r in self.clean_rows if r["employee_id"] == "EMP-1012")
        self.assertEqual(int(emp_1012["base_salary"]), 146000)
        self.assertEqual(emp_1012["record_updated_at"], "2026-11-01T14:30:00")

        q_1012 = [r for r in self.quarantine_rows if r["employee_id"] == "EMP-1012"]
        self.assertEqual(len(q_1012), 1)
        self.assertEqual(q_1012[0]["issue_code"], "CONFLICTING_DUPLICATE_EMPLOYEE_ID")
        self.assertEqual(int(q_1012[0]["base_salary"]), 140000)

    def test_future_hire_dates_quarantined(self) -> None:
        cutoff = date(2026, 12, 15)
        for row in self.clean_rows:
            self.assertLessEqual(date.fromisoformat(row["hire_date"]), cutoff)

        future_q = [r for r in self.quarantine_rows if r["issue_code"] == "FUTURE_HIRE_DATE"]
        self.assertEqual(len(future_q), 6)
        for row in future_q:
            self.assertGreater(date.fromisoformat(row["hire_date"]), cutoff)

    def test_department_averages_sql_matches_manual(self) -> None:
        depts = self.metrics["department_comparison"]
        self.assertEqual(len(depts), 6)
        for dept in depts:
            self.assertLessEqual(dept["diff"], 0.01)
            self.assertEqual(dept["sql_avg_salary"], dept["manual_avg_salary"])

    def test_rank_and_dense_rank_ties_present(self) -> None:
        tie_groups = self.metrics["salary_tie_groups"]
        self.assertGreater(len(tie_groups), 0)
        self.assertGreater(self.metrics["overall_kpis"]["rank_vs_dense_rank_divergent_rows"], 0)

    def test_salary_bands_and_monthly_trends_complete(self) -> None:
        band_total = sum(b["headcount"] for b in self.metrics["salary_band_distribution"])
        self.assertEqual(band_total, 200)

        trends = self.metrics["monthly_hiring_trends"]
        self.assertEqual(trends[-1]["cumulative_hires"], 200)
        for item in trends:
            self.assertLessEqual(item["hire_month"], "2026-12")

    def test_helper_functions(self) -> None:
        canon, changed = normalize_department("  human resources ")
        self.assertEqual(canon, "Human Resources")
        self.assertTrue(changed)

        self.assertEqual(assign_salary_band(59999)[0], 1)
        self.assertEqual(assign_salary_band(60000)[0], 2)
        self.assertEqual(assign_salary_band(135000)[0], 5)

    def test_notebook_is_valid_json(self) -> None:
        nb_path = PROJECT_ROOT / "notebooks" / "01_hr_salary_cleaning_and_eda.ipynb"
        data = json.loads(nb_path.read_text(encoding="utf-8"))
        self.assertEqual(data["nbformat"], 4)
        self.assertGreaterEqual(len(data["cells"]), 5)


if __name__ == "__main__":
    unittest.main()
