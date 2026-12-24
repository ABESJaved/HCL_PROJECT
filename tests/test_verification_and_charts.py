"""Tests for verification guards, SVG chart rendering, HTML preview, doc sync, and orchestrator."""

from __future__ import annotations

import csv
import shutil
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

from build_dashboard_preview import build_preview_html  # noqa: E402
from exceptions import SchemaValidationError  # noqa: E402
from check_docs_sync import (  # noqa: E402
    compare_sql_output_names,
    find_doc_discrepancies,
    find_undocumented_dax_measures,
)
from exceptions import VerificationError  # noqa: E402
from generate_analysis_and_charts import build_kpis_json, validate_chart_outputs  # noqa: E402
from io_utils import load_json  # noqa: E402
from render_charts_svg import render_charts_svg  # noqa: E402
from run_pipeline import run_full_pipeline  # noqa: E402
from verify_calculations import verify_all  # noqa: E402


class VerificationAndChartsTests(unittest.TestCase):
    def test_sql_output_sync_reports_missing_and_stale_names(self) -> None:
        self.assertEqual(
            compare_sql_output_names({"q1.csv", "q2.csv"}, {"q1.csv", "q3.csv"}),
            ["Missing SQL output file(s): q2.csv", "Unexpected SQL output file(s): q3.csv"],
        )

    def test_dax_sync_finds_measures_missing_from_guide(self) -> None:
        self.assertEqual(
            find_undocumented_dax_measures("Active Headcount =\nCOUNTROWS(fact)\n\nNew KPI =\nSUM(fact[x])", "`Active Headcount`"),
            ["New KPI"],
        )

    def test_employee_rank_dax_keeps_department_key_in_fact_context(self) -> None:
        dax = (PROJECT_ROOT / "powerbi" / "dax_measures.dax").read_text(encoding="utf-8")
        self.assertEqual(dax.count("ALLEXCEPT(fact_employee_compensation, fact_employee_compensation[department_key])"), 2)
        self.assertNotIn("ALLEXCEPT(fact_employee_compensation, dim_department[department_name])", dax)

    def test_svg_charts_are_well_formed_xml(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            kpis_path = build_kpis_json(PROJECT_ROOT / "data" / "processed", Path(td))
            svgs = render_charts_svg(kpis_path, Path(td) / "charts")
            self.assertEqual(len(svgs), 4)
            validate_chart_outputs(svgs)
            for svg in svgs:
                root = ET.fromstring(svg.read_text(encoding="utf-8"))
                self.assertTrue(root.tag.endswith("svg"))

    def test_kpis_json_contains_enriched_metrics_and_quarantine_impact(self) -> None:
        kpis = load_json(PROJECT_ROOT / "reports" / "kpis.json")
        ov = kpis["overall_kpis"]
        self.assertEqual(ov["median_base_salary"], 82750.0)
        self.assertEqual(ov["total_bonus_pool"], 757500)
        self.assertEqual(ov["bonus_pct_of_base"], 4.28)
        self.assertEqual(ov["salary_spread"], 121500)
        self.assertEqual(kpis["quarantine_impact"]["exact_dup_payroll"], 367000)

    def test_verify_all_raises_verification_error_on_sql_csv_mismatch(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            bad_out = Path(td) / "sql_outputs"
            bad_out.mkdir()
            shutil.copy2(
                PROJECT_ROOT / "reports" / "sql_outputs" / "q1_department_salary_rankings.csv",
                bad_out / "q1_department_salary_rankings.csv",
            )
            txt = (bad_out / "q1_department_salary_rankings.csv").read_text(encoding="utf-8")
            (bad_out / "q1_department_salary_rankings.csv").write_text(
                txt.replace("102388.89", "999999.99"),
                encoding="utf-8",
            )
            with self.assertRaises(VerificationError):
                verify_all(
                    PROJECT_ROOT / "data" / "processed",
                    outputs_dir=bad_out,
                    write_report=False,
                )

    def test_verify_all_requires_requested_sql_output_directory_and_files(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            missing_dir = Path(td) / "not-created"
            with self.assertRaisesRegex(VerificationError, "SQL output directory does not exist"):
                verify_all(PROJECT_ROOT / "data" / "processed", outputs_dir=missing_dir, write_report=False)

            empty_dir = Path(td) / "empty"
            empty_dir.mkdir()
            with self.assertRaisesRegex(VerificationError, "Missing required SQL output: q1_department"):
                verify_all(PROJECT_ROOT / "data" / "processed", outputs_dir=empty_dir, write_report=False)

    def test_verify_all_detects_corrupted_bonus_ratio_export_counts(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            outputs = Path(td) / "sql_outputs"
            shutil.copytree(PROJECT_ROOT / "reports" / "sql_outputs", outputs)
            q10_path = outputs / "q10_bonus_compensation_ratio.csv"
            with q10_path.open("r", newline="", encoding="utf-8") as fh:
                reader = csv.DictReader(fh)
                fields = reader.fieldnames
                rows = list(reader)
            rows[0]["headcount"] = str(int(rows[0]["headcount"]) + 1)
            with q10_path.open("w", newline="", encoding="utf-8") as fh:
                writer = csv.DictWriter(fh, fieldnames=fields)
                writer.writeheader()
                writer.writerows(rows)
            with self.assertRaisesRegex(VerificationError, "q10 grouped counts do not conserve"):
                verify_all(PROJECT_ROOT / "data" / "processed", outputs_dir=outputs, write_report=False)

    def test_verify_all_detects_corrupted_bonus_ratio_export_totals(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            outputs = Path(td) / "sql_outputs"
            shutil.copytree(PROJECT_ROOT / "reports" / "sql_outputs", outputs)
            q10_path = outputs / "q10_bonus_compensation_ratio.csv"
            with q10_path.open("r", newline="", encoding="utf-8") as fh:
                reader = csv.DictReader(fh)
                fields = reader.fieldnames
                rows = list(reader)
            rows[0]["total_bonus_pool"] = str(int(rows[0]["total_bonus_pool"]) + 1)
            with q10_path.open("w", newline="", encoding="utf-8") as fh:
                writer = csv.DictWriter(fh, fieldnames=fields)
                writer.writeheader()
                writer.writerows(rows)
            with self.assertRaisesRegex(VerificationError, "q10 bonus total mismatch"):
                verify_all(PROJECT_ROOT / "data" / "processed", outputs_dir=outputs, write_report=False)

    def test_preview_html_has_no_slice_truncation_and_escapes_script_tags(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "preview.html"
            build_preview_html(
                clean_csv=PROJECT_ROOT / "data" / "processed" / "hr_salaries_clean.csv",
                quarantine_csv=PROJECT_ROOT / "data" / "processed" / "data_quality_quarantine.csv",
                summary_json=PROJECT_ROOT / "data" / "processed" / "cleaning_summary.json",
                out_path=out,
            )
            content = out.read_text(encoding="utf-8")
            self.assertNotIn("ranked.slice(0, 60)", content)
            self.assertIn("escHtml(", content)
            self.assertIn("200 Active Records", content)

    def test_preview_rejects_invalid_cutoff_before_html_insertion(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            summary = Path(td) / "summary.json"
            summary.write_text('{"as_of_date":"2026-12-15</p><script>alert(1)</script>"}', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "valid ISO date"):
                build_preview_html(
                    clean_csv=PROJECT_ROOT / "data" / "processed" / "hr_salaries_clean.csv",
                    quarantine_csv=None,
                    summary_json=summary,
                    out_path=Path(td) / "preview.html",
                )

    def test_preview_rejects_incomplete_clean_csv_schema(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            clean_csv = Path(td) / "incomplete.csv"
            clean_csv.write_text("employee_id\nEMP-1\n", encoding="utf-8")
            with self.assertRaisesRegex(SchemaValidationError, "Missing required column"):
                build_preview_html(clean_csv, None, None, Path(td) / "preview.html")

    def test_docs_sync_passes_with_zero_discrepancies(self) -> None:
        self.assertEqual(find_doc_discrepancies(PROJECT_ROOT), [])

    def test_full_pipeline_orchestrator_in_isolated_temp_dir(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            summary = run_full_pipeline(
                project_root=PROJECT_ROOT,
                as_of_date=date(2026, 12, 15),
                work_dir=Path(td),
                chart_format="svg",
            )
            self.assertEqual(summary["clean_row_count"], 200)
            self.assertEqual(summary["quarantined_row_count"], 16)
            self.assertEqual(summary["sql_queries_exported"], 10)
            self.assertEqual(summary["charts_rendered"], 4)
            self.assertEqual(summary["verified_headcount"], 200)

    def test_full_pipeline_outputs_are_reproducible_across_runs(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            first_root = root / "first"
            second_root = root / "second"
            for work_dir in (first_root, second_root):
                run_full_pipeline(
                    project_root=PROJECT_ROOT,
                    as_of_date=date(2026, 12, 15),
                    work_dir=work_dir,
                    chart_format="svg",
                )

            relative_paths = [
                Path("data/processed/cleaning_summary.json"),
                Path("data/processed/verified_metrics.json"),
                Path("data/processed/hr_salaries_clean.csv"),
                Path("reports/kpis.json"),
                Path("powerbi/dashboard_preview.html"),
                *[Path("reports/sql_outputs") / path.name for path in (first_root / "reports/sql_outputs").glob("*.csv")],
                *[Path("reports/charts") / path.name for path in (first_root / "reports/charts").glob("*.svg")],
            ]
            for relative_path in relative_paths:
                with self.subTest(path=str(relative_path)):
                    self.assertEqual(
                        (first_root / relative_path).read_bytes(),
                        (second_root / relative_path).read_bytes(),
                    )


if __name__ == "__main__":
    unittest.main()
