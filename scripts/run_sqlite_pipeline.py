"""Build SQLite database from sql/schema_sqlite.sql, load cleaned Star-Schema
CSVs, run every query in sql/queries_sqlite.sql, and export each result to CSV.
"""

from __future__ import annotations

import csv
import re
import sqlite3
from pathlib import Path


def _load_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def _parse_named_queries(sql_text: str) -> list[tuple[str, str]]:
    """Split sql/queries_sqlite.sql into (output_filename, sql_statement) pairs."""
    pattern = re.compile(r"^--\s*QUERY:\s*(\S+\.csv)", re.MULTILINE)
    matches = list(pattern.finditer(sql_text))
    queries: list[tuple[str, str]] = []
    for idx, match in enumerate(matches):
        filename = match.group(1)
        start = match.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(sql_text)
        stmt = sql_text[start:end].strip().rstrip(";")
        if stmt:
            queries.append((filename, stmt))
    return queries


def run_sqlite_pipeline(
    schema_path: Path,
    queries_path: Path,
    clean_dir: Path,
    db_path: Path,
    outputs_dir: Path,
) -> list[tuple[str, int]]:
    """Create SQLite DB, load CSVs, execute all queries, and save CSV results."""
    if db_path.exists():
        db_path.unlink()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    outputs_dir.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(db_path)
    try:
        conn.executescript(schema_path.read_text(encoding="utf-8"))

        for row in _load_csv(clean_dir / "dim_department.csv"):
            conn.execute(
                "INSERT INTO dim_department VALUES (?, ?, ?, ?)",
                (int(row["department_key"]), row["department_code"], row["department_name"], row["department_group"]),
            )

        for row in _load_csv(clean_dir / "dim_salary_band.csv"):
            max_sal = int(row["max_salary"]) if row["max_salary"] != "" else None
            conn.execute(
                "INSERT INTO dim_salary_band VALUES (?, ?, ?, ?, ?)",
                (int(row["salary_band_key"]), row["salary_band_label"], int(row["min_salary"]), max_sal, int(row["band_sort_order"])),
            )

        for row in _load_csv(clean_dir / "dim_date.csv"):
            conn.execute(
                "INSERT INTO dim_date VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    int(row["date_key"]), row["full_date"], int(row["year_num"]),
                    int(row["quarter_num"]), row["quarter_label"], int(row["month_num"]),
                    row["month_name"], row["month_short"], row["year_month"],
                ),
            )

        for row in _load_csv(clean_dir / "fact_employee_compensation.csv"):
            conn.execute(
                "INSERT INTO fact_employee_compensation VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    int(row["employee_key"]), row["employee_id"], row["full_name"],
                    int(row["department_key"]), int(row["salary_band_key"]), int(row["hire_date_key"]),
                    row["hire_date"], row["job_title"], row["job_level"], row["education_level"],
                    row["employment_type"], row["location"], int(row["base_salary"]),
                    int(row["bonus"]), int(row["total_compensation"]),
                ),
            )

        conn.commit()

        exported: list[tuple[str, int]] = []
        for out_name, stmt in _parse_named_queries(queries_path.read_text(encoding="utf-8")):
            cur = conn.execute(stmt)
            headers = [desc[0] for desc in cur.description]
            rows = cur.fetchall()
            out_file = outputs_dir / out_name
            with out_file.open("w", newline="", encoding="utf-8") as fh:
                writer = csv.writer(fh)
                writer.writerow(headers)
                writer.writerows(rows)
            exported.append((out_name, len(rows)))

        return exported
    finally:
        conn.close()


def main() -> None:
    root = Path(__file__).resolve().parent.parent
    exported = run_sqlite_pipeline(
        schema_path=root / "sql" / "schema_sqlite.sql",
        queries_path=root / "sql" / "queries_sqlite.sql",
        clean_dir=root / "data" / "clean",
        db_path=root / "data" / "hr_analytics.db",
        outputs_dir=root / "reports" / "sql_outputs",
    )
    print("SQLite DB built and queries exported:")
    for name, count in exported:
        print(f"  - {name}: {count} rows")


if __name__ == "__main__":
    main()
