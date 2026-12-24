"""Automated end-to-end tests for the HR & Education Salary & Hiring Trends pipeline."""

from __future__ import annotations

import csv
import json
import subprocess
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

from clean_hr_data import assign_salary_band, normalize_department  # noqa: E402
from generate_dataset import generate_dataset_with_summary  # noqa: E402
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

    def test_invalid_as_of_date_is_reported_by_argparse(self) -> None:
        result = subprocess.run(
            [sys.executable, str(PROJECT_ROOT / "scripts" / "clean_hr_data.py"), "--as-of-date", "yesterday"],
            cwd=PROJECT_ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn("usage:", result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_generator_is_reproducible_for_a_seed(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            first = Path(td) / "first.csv"
            second = Path(td) / "second.csv"
            alternate = Path(td) / "alternate.csv"
            generate_dataset_with_summary(first, seed=42)
            generate_dataset_with_summary(second, seed=42)
            generate_dataset_with_summary(alternate, seed=43)
            self.assertEqual(first.read_bytes(), second.read_bytes())
            self.assertNotEqual(first.read_bytes(), alternate.read_bytes())

    def test_generator_rejects_cutoff_before_supported_hire_window(self) -> None:
        with tempfile.TemporaryDirectory() as td, self.assertRaisesRegex(ValueError, "must be on or after"):
            generate_dataset_with_summary(Path(td) / "never-written.csv", as_of_date=date(2023, 12, 31))

    def test_generator_keeps_injected_future_hires_after_custom_cutoff(self) -> None:
        cutoff = date(2028, 12, 15)
        with tempfile.TemporaryDirectory() as td:
            output = Path(td) / "custom-cutoff.csv"
            generate_dataset_with_summary(output, as_of_date=cutoff)
            with output.open("r", newline="", encoding="utf-8") as fh:
                future_dates = [
                    date.fromisoformat(row["hire_date"])
                    for row in csv.DictReader(fh)
                    if row["employee_id"] in {f"EMP-120{number}" for number in range(1, 7)}
                ]
        self.assertEqual(len(future_dates), 6)
        self.assertTrue(all(hire_date > cutoff for hire_date in future_dates))

    def test_notebook_is_valid_json_with_markdown_before_every_code_cell(self) -> None:
        nb_path = PROJECT_ROOT / "notebooks" / "01_hr_salary_cleaning_and_eda.ipynb"
        data = json.loads(nb_path.read_text(encoding="utf-8"))
        self.assertEqual(data["nbformat"], 4)
        cells = data["cells"]
        self.assertGreaterEqual(len(cells), 12)
        for idx, cell in enumerate(cells):
            if cell["cell_type"] == "code":
                self.assertGreater(idx, 0)
                self.assertEqual(cells[idx - 1]["cell_type"], "markdown")

    def test_dq_log_sql_outputs_kpis_and_charts_exist(self) -> None:
        dq_log_path = PROJECT_ROOT / "data" / "clean" / "data_quality_log.csv"
        self.assertTrue(dq_log_path.exists())
        with dq_log_path.open("r", newline="", encoding="utf-8") as fh:
            dq_rows = list(csv.DictReader(fh))
        self.assertEqual(list(dq_rows[0].keys()), ["issue", "rule_applied", "rows_affected"])

        sql_outputs = list((PROJECT_ROOT / "reports" / "sql_outputs").glob("q*.csv"))
        self.assertEqual(len(sql_outputs), 10)

        kpis = json.loads((PROJECT_ROOT / "reports" / "kpis.json").read_text(encoding="utf-8"))
        self.assertEqual(kpis["overall_kpis"]["active_headcount"], 200)
        self.assertGreaterEqual(len(kpis["assumptions"]), 3)

        charts = list((PROJECT_ROOT / "reports" / "charts").glob("*.png"))
        self.assertEqual(len(charts), 4)
        for chart in charts:
            self.assertGreater(chart.stat().st_size, 1024)

        svg_charts = list((PROJECT_ROOT / "reports" / "charts").glob("*.svg"))
        self.assertEqual(len(svg_charts), 4)
        for chart in svg_charts:
            self.assertGreater(chart.stat().st_size, 500)

        self.assertTrue((PROJECT_ROOT / "app" / "streamlit_app.py").exists())
        self.assertTrue((PROJECT_ROOT / "sql" / "schema_sqlite.sql").exists())
        self.assertTrue((PROJECT_ROOT / "docs" / "00_project_synopsis.md").exists())
        self.assertTrue((PROJECT_ROOT / "docs" / "00_srs.md").exists())
        self.assertTrue((PROJECT_ROOT / "docs" / "data_dictionary.csv").exists())


if __name__ == "__main__":
    unittest.main()
