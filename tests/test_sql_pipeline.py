"""Unit tests for SQLite schema loading, views, query parser, and Q1-Q10 outputs."""

from __future__ import annotations

import re
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

from db_utils import load_star_schema_into_sqlite  # noqa: E402
from exceptions import SchemaValidationError  # noqa: E402
from io_utils import load_csv_rows  # noqa: E402
from hr_config import RAW_TEXT_MAX_LENGTHS  # noqa: E402
from run_sqlite_pipeline import _parse_named_queries, run_sqlite_pipeline  # noqa: E402


class SqlPipelineTests(unittest.TestCase):
    def test_oracle_text_columns_use_explicit_character_semantics(self) -> None:
        ddl = (PROJECT_ROOT / "sql" / "01_ddl_star_schema.sql").read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"VARCHAR2\(\d+\)", ddl))
        for column, limit in RAW_TEXT_MAX_LENGTHS.items():
            self.assertRegex(ddl, rf"\b{column}\s+VARCHAR2\({limit} CHAR\)")

    def test_failed_database_build_preserves_existing_database_file(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db_path = Path(td) / "analytics.db"
            db_path.write_bytes(b"previous verified database")
            with self.assertRaises(FileNotFoundError):
                run_sqlite_pipeline(
                    schema_path=Path(td) / "missing-schema.sql",
                    queries_path=PROJECT_ROOT / "sql" / "queries_sqlite.sql",
                    clean_dir=PROJECT_ROOT / "data" / "clean",
                    db_path=db_path,
                    outputs_dir=Path(td) / "outputs",
                )
            self.assertEqual(db_path.read_bytes(), b"previous verified database")

    def test_successful_database_build_replaces_previous_database_atomically(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            db_path = root / "analytics.db"
            db_path.write_bytes(b"previous verified database")
            query_path = root / "query.sql"
            query_path.write_text("-- QUERY: result.csv\nSELECT COUNT(*) AS employee_count FROM fact_employee_compensation;", encoding="utf-8")
            run_sqlite_pipeline(
                schema_path=PROJECT_ROOT / "sql" / "schema_sqlite.sql",
                queries_path=query_path,
                clean_dir=PROJECT_ROOT / "data" / "clean",
                db_path=db_path,
                outputs_dir=root / "outputs",
            )
            conn = sqlite3.connect(db_path)
            try:
                self.assertEqual(conn.execute("PRAGMA integrity_check").fetchone()[0], "ok")
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM fact_employee_compensation").fetchone()[0], 200)
            finally:
                conn.close()

    def test_failed_query_preserves_existing_sql_exports(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            query_path = root / "queries.sql"
            query_path.write_text(
                "-- QUERY: first.csv\nSELECT 1 AS value;\n"
                "-- QUERY: second.csv\nSELECT missing_column FROM fact_employee_compensation;\n",
                encoding="utf-8",
            )
            outputs = root / "outputs"
            outputs.mkdir()
            (outputs / "first.csv").write_text("previous first\n", encoding="utf-8")
            (outputs / "second.csv").write_text("previous second\n", encoding="utf-8")

            with self.assertRaises(sqlite3.OperationalError):
                run_sqlite_pipeline(
                    schema_path=PROJECT_ROOT / "sql" / "schema_sqlite.sql",
                    queries_path=query_path,
                    clean_dir=PROJECT_ROOT / "data" / "clean",
                    db_path=root / "analytics.db",
                    outputs_dir=outputs,
                )
            self.assertEqual((outputs / "first.csv").read_text(encoding="utf-8"), "previous first\n")
            self.assertEqual((outputs / "second.csv").read_text(encoding="utf-8"), "previous second\n")
            self.assertEqual(list(outputs.glob(".sql-exports-*")), [])

    def test_query_runner_rejects_mutating_named_queries(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            query_path = root / "queries.sql"
            query_path.write_text(
                "-- QUERY: mutation.csv\nDELETE FROM fact_employee_compensation;",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(sqlite3.OperationalError, "readonly database"):
                run_sqlite_pipeline(
                    schema_path=PROJECT_ROOT / "sql" / "schema_sqlite.sql",
                    queries_path=query_path,
                    clean_dir=PROJECT_ROOT / "data" / "clean",
                    db_path=root / "analytics.db",
                    outputs_dir=root / "outputs",
                )
            self.assertEqual(list((root / "outputs").glob("*.csv")), [])

    def test_parse_named_queries_rejects_missing_duplicate_and_empty(self) -> None:
        with self.assertRaises(SchemaValidationError):
            _parse_named_queries("SELECT 1;")
        with self.assertRaises(SchemaValidationError):
            _parse_named_queries("-- QUERY: a.csv\nSELECT 1;\n-- QUERY: a.csv\nSELECT 2;")
        with self.assertRaises(SchemaValidationError):
            _parse_named_queries("-- QUERY: empty.csv\n   ;\n")
        with self.assertRaisesRegex(SchemaValidationError, "must be a filename"):
            _parse_named_queries("-- QUERY: ../outside.csv\nSELECT 1;\n")
        with self.assertRaisesRegex(SchemaValidationError, "must be a filename"):
            _parse_named_queries("-- QUERY: ..\\outside.csv\nSELECT 1;\n")

    def test_sqlite_pipeline_creates_all_views_and_ten_queries(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db_path = Path(td) / "test.db"
            out_dir = Path(td) / "sql_outputs"
            exported = run_sqlite_pipeline(
                schema_path=PROJECT_ROOT / "sql" / "schema_sqlite.sql",
                queries_path=PROJECT_ROOT / "sql" / "queries_sqlite.sql",
                clean_dir=PROJECT_ROOT / "data" / "clean",
                db_path=db_path,
                outputs_dir=out_dir,
                views_path=PROJECT_ROOT / "sql" / "views_sqlite.sql",
            )
            self.assertEqual(len(exported), 10)

            conn = sqlite3.connect(db_path)
            try:
                views = {
                    row[0]
                    for row in conn.execute("SELECT name FROM sqlite_master WHERE type='view'").fetchall()
                }
                self.assertTrue(
                    {
                        "vw_dept_salary_summary",
                        "vw_employee_salary_ranks",
                        "vw_monthly_hiring_trends",
                        "vw_salary_band_distribution",
                        "vw_education_employment_mix",
                        "vw_location_summary",
                    }.issubset(views)
                )
            finally:
                conn.close()

            # Q4 continuous month spine must contain 36 months including 2026-09 (0 hires)
            q4 = load_csv_rows(out_dir / "q4_monthly_hiring_mom_lag.csv")
            self.assertEqual(len(q4), 36)
            sep_2026 = next(r for r in q4 if r["hire_month"] == "2026-09")
            self.assertEqual(int(sep_2026["monthly_hires"]), 0)
            self.assertEqual(int(sep_2026["prev_month_hires"]), 2)
            self.assertEqual(int(sep_2026["mom_hire_delta"]), -2)
            self.assertEqual(int(q4[-1]["cumulative_hires"]), 200)

            # Q8 location summary sums to 200 employees
            q8 = load_csv_rows(out_dir / "q8_location_salary_summary.csv")
            self.assertEqual(sum(int(r["headcount"]) for r in q8), 200)

            # Q9 job level progression and Q10 bonus ratio cover active workforce
            q9 = load_csv_rows(out_dir / "q9_job_level_progression.csv")
            self.assertEqual(sum(int(r["headcount"]) for r in q9), 200)
            q10 = load_csv_rows(out_dir / "q10_bonus_compensation_ratio.csv")
            self.assertEqual(sum(int(r["headcount"]) for r in q10), 200)

    def test_schema_rejects_total_compensation_mismatch(self) -> None:
        conn = sqlite3.connect(":memory:")
        try:
            load_star_schema_into_sqlite(
                conn,
                PROJECT_ROOT / "sql" / "schema_sqlite.sql",
                PROJECT_ROOT / "data" / "clean",
            )
            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute(
                    "UPDATE fact_employee_compensation "
                    "SET total_compensation = base_salary + bonus + 1 WHERE employee_key = 1"
                )
        finally:
            conn.close()

    def test_oracle_schema_enforces_exact_compensation_arithmetic(self) -> None:
        ddl = (PROJECT_ROOT / "sql" / "01_ddl_star_schema.sql").read_text(encoding="utf-8")
        self.assertIn("CHECK (total_compensation = base_salary + bonus)", ddl)

    def test_year_over_year_query_keeps_zero_hire_department_years(self) -> None:
        conn = sqlite3.connect(":memory:")
        try:
            load_star_schema_into_sqlite(
                conn,
                PROJECT_ROOT / "sql" / "schema_sqlite.sql",
                PROJECT_ROOT / "data" / "clean",
            )
            department_key, department_name = conn.execute(
                "SELECT department_key, department_name FROM dim_department ORDER BY department_key LIMIT 1"
            ).fetchone()
            prior_year_hires = conn.execute(
                """SELECT COUNT(*)
                   FROM fact_employee_compensation f
                   JOIN dim_date dt ON dt.date_key = f.hire_date_key
                   WHERE f.department_key = ? AND dt.year_num = 2024""",
                (department_key,),
            ).fetchone()[0]
            conn.execute(
                """DELETE FROM fact_employee_compensation
                   WHERE department_key = ? AND hire_date_key IN
                     (SELECT date_key FROM dim_date WHERE year_num = 2025)""",
                (department_key,),
            )

            sql_text = (PROJECT_ROOT / "sql" / "queries_sqlite.sql").read_text(encoding="utf-8")
            query = dict(_parse_named_queries(sql_text))["q7_hiring_by_dept_and_year.csv"]
            row = conn.execute(query).fetchall()
            zero_year = next(item for item in row if item[0] == department_name and item[1] == 2025)
            self.assertEqual(zero_year[2], 0)
            self.assertEqual(zero_year[3], prior_year_hires)
            self.assertEqual(zero_year[4], -prior_year_hires)
        finally:
            conn.close()

    def test_oracle_year_over_year_query_builds_contiguous_year_spine(self) -> None:
        sql = (PROJECT_ROOT / "sql" / "03_analysis_queries.sql").read_text(encoding="utf-8")
        query = sql.split("-- Query 8: Year-over-Year Hiring Growth by Department", 1)[1]
        self.assertIn("CONNECT BY LEVEL <= max_year - min_year + 1", query)
        self.assertIn("CROSS JOIN years y", query)
        self.assertIn("LEFT JOIN fact_employee_compensation f", query)


if __name__ == "__main__":
    unittest.main()
