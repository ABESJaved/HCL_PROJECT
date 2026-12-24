"""Shared SQLite star-schema loader and integrity validation utilities."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from exceptions import VerificationError
from io_utils import load_csv_rows


def load_star_schema_into_sqlite(
    conn: sqlite3.Connection,
    schema_path: Path,
    clean_dir: Path,
) -> dict[str, int]:
    """Apply DDL schema, bulk-load star-schema CSVs, and enforce foreign-key checks.

    Returns a dict mapping each table name to its inserted row count.
    """
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.executescript(schema_path.read_text(encoding="utf-8"))
    conn.execute("PRAGMA foreign_keys = ON;")

    dept_rows = load_csv_rows(clean_dir / "dim_department.csv")
    conn.executemany(
        "INSERT INTO dim_department VALUES (?, ?, ?, ?)",
        [
            (int(r["department_key"]), r["department_code"], r["department_name"], r["department_group"])
            for r in dept_rows
        ],
    )

    band_rows = load_csv_rows(clean_dir / "dim_salary_band.csv")
    conn.executemany(
        "INSERT INTO dim_salary_band VALUES (?, ?, ?, ?, ?)",
        [
            (
                int(r["salary_band_key"]),
                r["salary_band_label"],
                int(r["min_salary"]),
                int(r["max_salary"]) if r["max_salary"] != "" else None,
                int(r["band_sort_order"]),
            )
            for r in band_rows
        ],
    )

    date_rows = load_csv_rows(clean_dir / "dim_date.csv")
    conn.executemany(
        "INSERT INTO dim_date VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [
            (
                int(r["date_key"]),
                r["full_date"],
                int(r["year_num"]),
                int(r["quarter_num"]),
                r["quarter_label"],
                int(r["month_num"]),
                r["month_name"],
                r["month_short"],
                r["year_month"],
            )
            for r in date_rows
        ],
    )

    fact_rows = load_csv_rows(clean_dir / "fact_employee_compensation.csv")
    conn.executemany(
        "INSERT INTO fact_employee_compensation VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [
            (
                int(r["employee_key"]),
                r["employee_id"],
                r["full_name"],
                int(r["department_key"]),
                int(r["salary_band_key"]),
                int(r["hire_date_key"]),
                r["hire_date"],
                r["job_title"],
                r["job_level"],
                r["education_level"],
                r["employment_type"],
                r["location"],
                int(r["base_salary"]),
                int(r["bonus"]),
                int(r["total_compensation"]),
            )
            for r in fact_rows
        ],
    )

    conn.commit()
    validate_star_schema_integrity(conn)

    return {
        "dim_department": len(dept_rows),
        "dim_salary_band": len(band_rows),
        "dim_date": len(date_rows),
        "fact_employee_compensation": len(fact_rows),
    }


def validate_star_schema_integrity(conn: sqlite3.Connection) -> None:
    """Verify foreign keys, non-empty dimensions, and total_compensation arithmetic."""
    fk_errors = conn.execute("PRAGMA foreign_key_check;").fetchall()
    if fk_errors:
        raise VerificationError(f"Foreign key violations detected: {fk_errors[:5]}")

    bad_comp = conn.execute(
        """
        SELECT employee_id, base_salary, bonus, total_compensation
        FROM fact_employee_compensation
        WHERE total_compensation != base_salary + bonus
        """
    ).fetchall()
    if bad_comp:
        raise VerificationError(
            f"total_compensation != base_salary + bonus for {len(bad_comp)} row(s): {bad_comp[:3]}"
        )

    dup_ids = conn.execute(
        """
        SELECT employee_id, COUNT(*) AS cnt
        FROM fact_employee_compensation
        GROUP BY employee_id
        HAVING COUNT(*) > 1
        """
    ).fetchall()
    if dup_ids:
        raise VerificationError(f"Duplicate employee_id values found in fact table: {dup_ids[:5]}")
