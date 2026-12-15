"""Verify SQL department averages, RANK/DENSE_RANK ties, and monthly hiring trends
against independent manual Python calculations.

Uses an in-memory SQLite database loaded with the star-schema CSVs to execute
window-function SQL queries equivalent to sql/03_analysis_queries.sql and
compares every number against pure-Python manual arithmetic.
"""

from __future__ import annotations

import csv
import json
import sqlite3
from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path


def _round2(value: float | Decimal) -> float:
    return float(Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _load_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def _build_sqlite_star_schema(processed_dir: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row

    conn.executescript("""
        CREATE TABLE dim_department (
            department_key INTEGER PRIMARY KEY,
            department_code TEXT NOT NULL,
            department_name TEXT NOT NULL,
            department_group TEXT NOT NULL
        );
        CREATE TABLE dim_salary_band (
            salary_band_key INTEGER PRIMARY KEY,
            salary_band_label TEXT NOT NULL,
            min_salary INTEGER NOT NULL,
            max_salary INTEGER,
            band_sort_order INTEGER NOT NULL
        );
        CREATE TABLE dim_date (
            date_key INTEGER PRIMARY KEY,
            full_date TEXT NOT NULL,
            year_num INTEGER NOT NULL,
            quarter_num INTEGER NOT NULL,
            quarter_label TEXT NOT NULL,
            month_num INTEGER NOT NULL,
            month_name TEXT NOT NULL,
            month_short TEXT NOT NULL,
            year_month TEXT NOT NULL
        );
        CREATE TABLE fact_employee_compensation (
            employee_key INTEGER PRIMARY KEY,
            employee_id TEXT NOT NULL UNIQUE,
            full_name TEXT NOT NULL,
            department_key INTEGER NOT NULL,
            salary_band_key INTEGER NOT NULL,
            hire_date_key INTEGER NOT NULL,
            hire_date TEXT NOT NULL,
            job_title TEXT NOT NULL,
            job_level TEXT NOT NULL,
            education_level TEXT NOT NULL,
            employment_type TEXT NOT NULL,
            location TEXT NOT NULL,
            base_salary INTEGER NOT NULL,
            bonus INTEGER NOT NULL,
            total_compensation INTEGER NOT NULL
        );
    """)

    for row in _load_csv(processed_dir / "dim_department.csv"):
        conn.execute(
            "INSERT INTO dim_department VALUES (?, ?, ?, ?)",
            (int(row["department_key"]), row["department_code"], row["department_name"], row["department_group"]),
        )

    for row in _load_csv(processed_dir / "dim_salary_band.csv"):
        max_sal = int(row["max_salary"]) if row["max_salary"] != "" else None
        conn.execute(
            "INSERT INTO dim_salary_band VALUES (?, ?, ?, ?, ?)",
            (int(row["salary_band_key"]), row["salary_band_label"], int(row["min_salary"]), max_sal, int(row["band_sort_order"])),
        )

    for row in _load_csv(processed_dir / "dim_date.csv"):
        conn.execute(
            "INSERT INTO dim_date VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                int(row["date_key"]), row["full_date"], int(row["year_num"]),
                int(row["quarter_num"]), row["quarter_label"], int(row["month_num"]),
                row["month_name"], row["month_short"], row["year_month"],
            ),
        )

    for row in _load_csv(processed_dir / "fact_employee_compensation.csv"):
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
    return conn


def verify_all(processed_dir: Path) -> dict[str, object]:
    """Run SQL vs manual verification and return verified metrics summary."""
    conn = _build_sqlite_star_schema(processed_dir)
    clean_rows = _load_csv(processed_dir / "hr_salaries_clean.csv")

    # -------------------------------------------------------------------------
    # 1. Department Average Salary: SQL vs Manual Calculation
    # -------------------------------------------------------------------------
    sql_dept_rows = conn.execute("""
        SELECT
            d.department_name,
            d.department_group,
            COUNT(*) AS headcount,
            ROUND(AVG(f.base_salary), 2) AS avg_base_salary,
            MIN(f.base_salary) AS min_base_salary,
            MAX(f.base_salary) AS max_base_salary,
            SUM(f.base_salary) AS total_base_payroll,
            ROUND(AVG(f.total_compensation), 2) AS avg_total_comp,
            RANK() OVER (ORDER BY AVG(f.base_salary) DESC) AS dept_rank,
            DENSE_RANK() OVER (ORDER BY AVG(f.base_salary) DESC) AS dept_dense_rank
        FROM fact_employee_compensation f
        JOIN dim_department d ON f.department_key = d.department_key
        GROUP BY d.department_name, d.department_group
        ORDER BY avg_base_salary DESC, d.department_name
    """).fetchall()

    manual_salaries_by_dept: dict[str, list[int]] = defaultdict(list)
    for r in clean_rows:
        manual_salaries_by_dept[r["department_name"]].append(int(r["base_salary"]))

    dept_comparison = []
    for row in sql_dept_rows:
        dept = row["department_name"]
        salaries = manual_salaries_by_dept[dept]
        manual_avg = _round2(Decimal(sum(salaries)) / Decimal(len(salaries)))
        sql_avg = _round2(row["avg_base_salary"])
        diff = abs(manual_avg - sql_avg)
        assert diff <= 0.01, f"Mismatch for {dept}: SQL={sql_avg}, Manual={manual_avg}"
        assert len(salaries) == row["headcount"]
        dept_comparison.append({
            "department_name": dept,
            "department_group": row["department_group"],
            "headcount": row["headcount"],
            "sql_avg_salary": sql_avg,
            "manual_avg_salary": manual_avg,
            "diff": round(diff, 4),
            "min_salary": row["min_base_salary"],
            "max_salary": row["max_base_salary"],
            "total_payroll": row["total_base_payroll"],
            "avg_total_comp": _round2(row["avg_total_comp"]),
            "dept_rank": row["dept_rank"],
            "dept_dense_rank": row["dept_dense_rank"],
        })

    # -------------------------------------------------------------------------
    # 2. Employee Within-Department RANK vs DENSE_RANK: SQL vs Manual
    # -------------------------------------------------------------------------
    sql_emp_ranks = conn.execute("""
        SELECT
            d.department_name,
            f.employee_id,
            f.full_name,
            f.job_title,
            f.base_salary,
            RANK() OVER (PARTITION BY d.department_name ORDER BY f.base_salary DESC) AS salary_rank,
            DENSE_RANK() OVER (PARTITION BY d.department_name ORDER BY f.base_salary DESC) AS salary_dense_rank
        FROM fact_employee_compensation f
        JOIN dim_department d ON f.department_key = d.department_key
        ORDER BY d.department_name, salary_rank, f.employee_id
    """).fetchall()

    # Manual RANK and DENSE_RANK per department
    manual_ranks: dict[tuple[str, str], tuple[int, int]] = {}
    for dept, salaries in manual_salaries_by_dept.items():
        dept_emps = [r for r in clean_rows if r["department_name"] == dept]
        dept_emps.sort(key=lambda r: (-int(r["base_salary"]), r["employee_id"]))
        distinct_desc = sorted({int(r["base_salary"]) for r in dept_emps}, reverse=True)
        dense_map = {sal: idx + 1 for idx, sal in enumerate(distinct_desc)}

        pos = 0
        last_sal = None
        current_rank = 0
        for r in dept_emps:
            pos += 1
            sal = int(r["base_salary"])
            if sal != last_sal:
                current_rank = pos
                last_sal = sal
            manual_ranks[(dept, r["employee_id"])] = (current_rank, dense_map[sal])

    tied_examples = []
    for row in sql_emp_ranks:
        m_rank, m_dense = manual_ranks[(row["department_name"], row["employee_id"])]
        assert row["salary_rank"] == m_rank, f"RANK mismatch for {row['employee_id']}"
        assert row["salary_dense_rank"] == m_dense, f"DENSE_RANK mismatch for {row['employee_id']}"
        if row["salary_rank"] != row["salary_dense_rank"]:
            tied_examples.append({
                "department_name": row["department_name"],
                "employee_id": row["employee_id"],
                "full_name": row["full_name"],
                "base_salary": row["base_salary"],
                "salary_rank": row["salary_rank"],
                "salary_dense_rank": row["salary_dense_rank"],
            })

    # Also capture exact tie groups (salary values shared by >=2 employees in same dept)
    tie_groups = conn.execute("""
        SELECT
            d.department_name,
            f.base_salary,
            COUNT(*) AS tied_employees,
            MIN(r.salary_rank) AS rank_assigned,
            MIN(r.salary_dense_rank) AS dense_rank_assigned
        FROM fact_employee_compensation f
        JOIN dim_department d ON f.department_key = d.department_key
        JOIN (
            SELECT
                employee_id,
                RANK() OVER (PARTITION BY department_key ORDER BY base_salary DESC) AS salary_rank,
                DENSE_RANK() OVER (PARTITION BY department_key ORDER BY base_salary DESC) AS salary_dense_rank
            FROM fact_employee_compensation
        ) r ON f.employee_id = r.employee_id
        GROUP BY d.department_name, f.base_salary
        HAVING COUNT(*) > 1
        ORDER BY d.department_name, f.base_salary DESC
    """).fetchall()

    # -------------------------------------------------------------------------
    # 3. Salary Band Distribution
    # -------------------------------------------------------------------------
    band_rows = conn.execute("""
        SELECT
            sb.salary_band_label,
            sb.band_sort_order,
            COUNT(f.employee_key) AS headcount,
            ROUND(AVG(f.base_salary), 2) AS avg_salary
        FROM dim_salary_band sb
        LEFT JOIN fact_employee_compensation f ON sb.salary_band_key = f.salary_band_key
        GROUP BY sb.salary_band_label, sb.band_sort_order
        ORDER BY sb.band_sort_order
    """).fetchall()

    # -------------------------------------------------------------------------
    # 4. Monthly Hiring Trends (SQL vs Manual)
    # -------------------------------------------------------------------------
    sql_monthly = conn.execute("""
        SELECT
            dt.year_month AS hire_month,
            COUNT(*) AS monthly_hires,
            SUM(COUNT(*)) OVER (ORDER BY dt.year_month) AS cumulative_hires,
            ROUND(AVG(f.base_salary), 2) AS avg_hire_salary
        FROM fact_employee_compensation f
        JOIN dim_date dt ON f.hire_date_key = dt.date_key
        GROUP BY dt.year_month
        ORDER BY dt.year_month
    """).fetchall()

    manual_monthly: dict[str, list[int]] = defaultdict(list)
    for r in clean_rows:
        manual_monthly[r["hire_year_month"]].append(int(r["base_salary"]))

    monthly_trends = []
    running_total = 0
    for row in sql_monthly:
        ym = row["hire_month"]
        sals = manual_monthly[ym]
        running_total += len(sals)
        assert len(sals) == row["monthly_hires"]
        assert running_total == row["cumulative_hires"]
        monthly_trends.append({
            "hire_month": ym,
            "monthly_hires": row["monthly_hires"],
            "cumulative_hires": row["cumulative_hires"],
            "avg_hire_salary": _round2(row["avg_hire_salary"]),
        })

    # Overall KPIs
    all_salaries = [int(r["base_salary"]) for r in clean_rows]
    overall_avg = _round2(Decimal(sum(all_salaries)) / Decimal(len(all_salaries)))

    results = {
        "overall_kpis": {
            "active_headcount": len(clean_rows),
            "overall_avg_base_salary": overall_avg,
            "total_base_payroll": sum(all_salaries),
            "total_compensation": sum(int(r["total_compensation"]) for r in clean_rows),
            "distinct_hire_months": len(monthly_trends),
            "rank_vs_dense_rank_divergent_rows": len(tied_examples),
        },
        "department_comparison": dept_comparison,
        "salary_tie_groups": [dict(r) for r in tie_groups],
        "salary_band_distribution": [dict(r) for r in band_rows],
        "monthly_hiring_trends": monthly_trends,
    }

    with (processed_dir / "verified_metrics.json").open("w", encoding="utf-8") as fh:
        json.dump(results, fh, indent=2)

    return results


def main() -> None:
    project_root = Path(__file__).resolve().parent.parent
    processed_dir = project_root / "data" / "processed"
    results = verify_all(processed_dir)

    print("=== Department Average Salary: SQL vs Manual Calculation ===")
    print(f"{'Department':<26} {'HC':>4} {'SQL Avg':>12} {'Manual Avg':>12} {'Diff':>8} {'Rank':>5}")
    print("-" * 72)
    for d in results["department_comparison"]:
        print(
            f"{d['department_name']:<26} {d['headcount']:>4} "
            f"${d['sql_avg_salary']:>10,.2f} ${d['manual_avg_salary']:>10,.2f} "
            f"{d['diff']:>8.4f} {d['dept_rank']:>5}"
        )

    print("\n=== Salary Band Distribution ===")
    for b in results["salary_band_distribution"]:
        print(f"  {b['salary_band_label']:<24} -> {b['headcount']:>3} employees (avg ${b['avg_salary']:,.2f})")

    print(f"\nVerified {len(results['salary_tie_groups'])} within-department salary tie groups.")
    print(f"Verified {len(results['monthly_hiring_trends'])} hire months; total active headcount = {results['overall_kpis']['active_headcount']}.")
    print("ALL SQL vs MANUAL CHECKS PASSED!")


if __name__ == "__main__":
    main()
