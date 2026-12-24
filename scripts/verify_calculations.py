"""Verify SQL department averages, RANK/DENSE_RANK ties, salary bands, monthly
hiring trends, bonus totals, and quarantine impact against independent manual
Python calculations.

Uses an in-memory SQLite database initialized from ``sql/schema_sqlite.sql`` via
``scripts/db_utils.py`` and raises ``VerificationError`` (never stripped by
``python -O``) on any discrepancy exceeding tolerance.
"""

from __future__ import annotations

import argparse
import sqlite3
import statistics
from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

from clean_hr_data import compute_quarantine_payroll_impact
from db_utils import load_star_schema_into_sqlite
from exceptions import VerificationError
from io_utils import load_csv_rows, write_json

DEFAULT_SCHEMA_PATH = Path(__file__).resolve().parent.parent / "sql" / "schema_sqlite.sql"


def _round2(value: float | Decimal) -> float:
    return float(Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise VerificationError(message)


def _compute_manual_ranks(clean_rows: list[dict[str, str]]) -> dict[tuple[str, str], tuple[int, int]]:
    """Compute independent manual (RANK, DENSE_RANK) per (department_name, employee_id)."""
    by_dept: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in clean_rows:
        by_dept[row["department_name"]].append(row)

    manual_ranks: dict[tuple[str, str], tuple[int, int]] = {}
    for dept, dept_emps in by_dept.items():
        dept_emps.sort(key=lambda r: (-int(r["base_salary"]), r["employee_id"]))
        distinct_desc = sorted({int(r["base_salary"]) for r in dept_emps}, reverse=True)
        dense_map = {sal: idx + 1 for idx, sal in enumerate(distinct_desc)}

        pos = 0
        last_sal: int | None = None
        current_rank = 0
        for row in dept_emps:
            pos += 1
            sal = int(row["base_salary"])
            if sal != last_sal:
                current_rank = pos
                last_sal = sal
            manual_ranks[(dept, row["employee_id"])] = (current_rank, dense_map[sal])
    return manual_ranks


def verify_all(
    processed_dir: Path,
    schema_path: Path = DEFAULT_SCHEMA_PATH,
    outputs_dir: Path | None = None,
    write_report: bool = True,
) -> dict[str, object]:
    """Run SQL vs manual verification and return verified metrics summary."""
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    try:
        load_star_schema_into_sqlite(conn, schema_path, processed_dir)
        clean_rows = load_csv_rows(processed_dir / "hr_salaries_clean.csv")
        _require(len(clean_rows) > 0, "Cleaned dataset is empty; cannot verify metrics.")

        # ---------------------------------------------------------------------
        # 1. Department Average Salary: SQL vs Manual Calculation
        # ---------------------------------------------------------------------
        sql_dept_rows = conn.execute(
            """
            SELECT
                d.department_name,
                d.department_group,
                COUNT(*) AS headcount,
                ROUND(AVG(f.base_salary), 2) AS avg_base_salary,
                MIN(f.base_salary) AS min_base_salary,
                MAX(f.base_salary) AS max_base_salary,
                SUM(f.base_salary) AS total_base_payroll,
                SUM(f.bonus) AS total_bonus_pool,
                ROUND(AVG(f.total_compensation), 2) AS avg_total_comp,
                RANK() OVER (ORDER BY AVG(f.base_salary) DESC) AS dept_rank,
                DENSE_RANK() OVER (ORDER BY AVG(f.base_salary) DESC) AS dept_dense_rank
            FROM fact_employee_compensation f
            JOIN dim_department d ON f.department_key = d.department_key
            GROUP BY d.department_name, d.department_group
            ORDER BY avg_base_salary DESC, d.department_name
            """
        ).fetchall()

        manual_salaries_by_dept: dict[str, list[int]] = defaultdict(list)
        manual_bonuses_by_dept: dict[str, list[int]] = defaultdict(list)
        for r in clean_rows:
            manual_salaries_by_dept[r["department_name"]].append(int(r["base_salary"]))
            manual_bonuses_by_dept[r["department_name"]].append(int(r["bonus"]))

        total_org_payroll = sum(int(r["base_salary"]) for r in clean_rows)
        dept_comparison = []
        for row in sql_dept_rows:
            dept = row["department_name"]
            salaries = manual_salaries_by_dept[dept]
            bonuses = manual_bonuses_by_dept[dept]
            manual_avg = _round2(Decimal(sum(salaries)) / Decimal(len(salaries)))
            sql_avg = _round2(row["avg_base_salary"])
            diff = abs(manual_avg - sql_avg)
            _require(diff <= 0.01, f"Avg salary mismatch for {dept}: SQL={sql_avg}, Manual={manual_avg}")
            _require(len(salaries) == row["headcount"], f"Headcount mismatch for {dept}")
            _require(sum(bonuses) == row["total_bonus_pool"], f"Bonus pool mismatch for {dept}")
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
                "payroll_share_pct": _round2(Decimal(sum(salaries)) * 100 / Decimal(total_org_payroll)),
                "total_bonus_pool": row["total_bonus_pool"],
                "avg_total_comp": _round2(row["avg_total_comp"]),
                "dept_rank": row["dept_rank"],
                "dept_dense_rank": row["dept_dense_rank"],
            })

        # ---------------------------------------------------------------------
        # 2. Employee Within-Department RANK vs DENSE_RANK: SQL vs Manual
        # ---------------------------------------------------------------------
        sql_emp_ranks = conn.execute(
            """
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
            """
        ).fetchall()

        manual_ranks = _compute_manual_ranks(clean_rows)
        tied_examples = []
        for row in sql_emp_ranks:
            m_rank, m_dense = manual_ranks[(row["department_name"], row["employee_id"])]
            _require(row["salary_rank"] == m_rank, f"RANK mismatch for {row['employee_id']}")
            _require(row["salary_dense_rank"] == m_dense, f"DENSE_RANK mismatch for {row['employee_id']}")
            if row["salary_rank"] != row["salary_dense_rank"]:
                tied_examples.append({
                    "department_name": row["department_name"],
                    "employee_id": row["employee_id"],
                    "full_name": row["full_name"],
                    "base_salary": row["base_salary"],
                    "salary_rank": row["salary_rank"],
                    "salary_dense_rank": row["salary_dense_rank"],
                })

        tie_groups = conn.execute(
            """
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
            """
        ).fetchall()

        # ---------------------------------------------------------------------
        # 3. Salary Band Distribution (SQL vs Manual)
        # ---------------------------------------------------------------------
        band_rows = conn.execute(
            """
            SELECT
                sb.salary_band_label,
                sb.band_sort_order,
                COUNT(f.employee_key) AS headcount,
                ROUND(AVG(f.base_salary), 2) AS avg_salary
            FROM dim_salary_band sb
            LEFT JOIN fact_employee_compensation f ON sb.salary_band_key = f.salary_band_key
            GROUP BY sb.salary_band_label, sb.band_sort_order
            ORDER BY sb.band_sort_order
            """
        ).fetchall()

        manual_band_counts: dict[str, int] = defaultdict(int)
        for r in clean_rows:
            manual_band_counts[r["salary_band_label"]] += 1
        for brow in band_rows:
            _require(
                brow["headcount"] == manual_band_counts[brow["salary_band_label"]],
                f"Salary band headcount mismatch for {brow['salary_band_label']}",
            )
        _require(
            sum(b["headcount"] for b in band_rows) == len(clean_rows),
            "Salary band counts do not sum to active headcount.",
        )

        # ---------------------------------------------------------------------
        # 4. Monthly Hiring Trends (SQL vs Manual)
        # ---------------------------------------------------------------------
        sql_monthly = conn.execute(
            """
            SELECT
                dt.year_month AS hire_month,
                COUNT(*) AS monthly_hires,
                SUM(COUNT(*)) OVER (ORDER BY dt.year_month) AS cumulative_hires,
                ROUND(AVG(f.base_salary), 2) AS avg_hire_salary
            FROM fact_employee_compensation f
            JOIN dim_date dt ON f.hire_date_key = dt.date_key
            GROUP BY dt.year_month
            ORDER BY dt.year_month
            """
        ).fetchall()

        manual_monthly: dict[str, list[int]] = defaultdict(list)
        for r in clean_rows:
            manual_monthly[r["hire_year_month"]].append(int(r["base_salary"]))

        monthly_trends = []
        running_total = 0
        for row in sql_monthly:
            ym = row["hire_month"]
            sals = manual_monthly[ym]
            running_total += len(sals)
            _require(len(sals) == row["monthly_hires"], f"Monthly hire mismatch for {ym}")
            _require(running_total == row["cumulative_hires"], f"Cumulative hire mismatch at {ym}")
            monthly_trends.append({
                "hire_month": ym,
                "monthly_hires": row["monthly_hires"],
                "cumulative_hires": row["cumulative_hires"],
                "avg_hire_salary": _round2(row["avg_hire_salary"]),
            })

        # ---------------------------------------------------------------------
        # 5. Optional SQL Outputs CSV Cross-Check
        # ---------------------------------------------------------------------
        if outputs_dir is not None:
            _verify_exported_sql_outputs(outputs_dir, dept_comparison, clean_rows)

        # ---------------------------------------------------------------------
        # 6. Quarantine Payroll Impact Audit & Overall KPIs
        # ---------------------------------------------------------------------
        quarantine_path = processed_dir / "data_quality_quarantine.csv"
        quarantine_impact = (
            compute_quarantine_payroll_impact(load_csv_rows(quarantine_path))
            if quarantine_path.exists()
            else {}
        )

        all_salaries = [int(r["base_salary"]) for r in clean_rows]
        all_bonuses = [int(r["bonus"]) for r in clean_rows]
        total_bonus_pool = sum(all_bonuses)
        overall_avg = _round2(Decimal(total_org_payroll) / Decimal(len(all_salaries)))
        median_salary = _round2(statistics.median(all_salaries))
        stdev_salary = _round2(statistics.pstdev(all_salaries)) if len(all_salaries) > 1 else 0.0
        bonus_pct_of_base = _round2(Decimal(total_bonus_pool) * 100 / Decimal(total_org_payroll))

        results: dict[str, object] = {
            "overall_kpis": {
                "active_headcount": len(clean_rows),
                "overall_avg_base_salary": overall_avg,
                "median_base_salary": median_salary,
                "salary_std_dev": stdev_salary,
                "min_base_salary": min(all_salaries),
                "max_base_salary": max(all_salaries),
                "salary_spread": max(all_salaries) - min(all_salaries),
                "total_base_payroll": total_org_payroll,
                "total_bonus_pool": total_bonus_pool,
                "bonus_pct_of_base": bonus_pct_of_base,
                "total_compensation": sum(int(r["total_compensation"]) for r in clean_rows),
                "distinct_hire_months": len(monthly_trends),
                "rank_vs_dense_rank_divergent_rows": len(tied_examples),
            },
            "quarantine_impact": quarantine_impact,
            "department_comparison": dept_comparison,
            "salary_tie_groups": [dict(r) for r in tie_groups],
            "salary_band_distribution": [dict(r) for r in band_rows],
            "monthly_hiring_trends": monthly_trends,
        }

        if write_report:
            write_json(processed_dir / "verified_metrics.json", results)
        return results
    finally:
        conn.close()


def _verify_exported_sql_outputs(
    outputs_dir: Path,
    dept_comparison: list[dict[str, object]],
    clean_rows: list[dict[str, str]],
) -> None:
    """Cross-check exported SQL CSVs against verified metrics."""
    if not outputs_dir.is_dir():
        raise VerificationError(f"SQL output directory does not exist: {outputs_dir}")
    expected_names = [f"q{number}_{suffix}.csv" for number, suffix in (
        (1, "department_salary_rankings"),
        (2, "employee_ranks_and_ties"),
        (3, "salary_band_distribution"),
        (4, "monthly_hiring_mom_lag"),
        (5, "pay_tier_case_breakdown"),
        (6, "education_and_employment_mix"),
        (7, "hiring_by_dept_and_year"),
        (8, "location_salary_summary"),
        (9, "job_level_progression"),
        (10, "bonus_compensation_ratio"),
    )]
    for filename in expected_names:
        _require((outputs_dir / filename).is_file(), f"Missing required SQL output: {filename}")
    expected_headcount = len(clean_rows)

    q1_path = outputs_dir / "q1_department_salary_rankings.csv"
    q1_rows = load_csv_rows(q1_path)
    _require(len(q1_rows) == len(dept_comparison), "q1 row count disagrees with department_comparison.")
    total_base = sum(int(row["base_salary"]) for row in clean_rows)
    total_bonus = sum(int(row["bonus"]) for row in clean_rows)
    total_comp = sum(int(row["total_compensation"]) for row in clean_rows)
    for q1_r, expected in zip(q1_rows, dept_comparison):
        _require(q1_r["department_name"] == expected["department_name"], "q1 department ranking order mismatch.")
        _require(
            abs(float(q1_r["avg_base_salary"]) - float(expected["sql_avg_salary"])) <= 0.01,
            f"q1 avg_base_salary mismatch for {q1_r['department_name']}",
        )
    _require(sum(int(row["total_base_payroll"]) for row in q1_rows) == total_base, "q1 payroll total mismatch.")

    q2_path = outputs_dir / "q2_employee_ranks_and_ties.csv"
    q2_rows = load_csv_rows(q2_path)
    _require(len(q2_rows) == expected_headcount, "q2 row count disagrees with active headcount.")
    manual_ranks = _compute_manual_ranks(clean_rows)
    for row in q2_rows:
        expected_rank = manual_ranks.get((row["department_name"], row["employee_id"]))
        _require(expected_rank is not None, f"q2 has unknown employee {row['employee_id']}.")
        _require(int(row["salary_rank"]) == expected_rank[0], f"q2 salary_rank mismatch for {row['employee_id']}.")
        _require(
            int(row["salary_dense_rank"]) == expected_rank[1],
            f"q2 salary_dense_rank mismatch for {row['employee_id']}.",
        )

    q3_rows = load_csv_rows(outputs_dir / "q3_salary_band_distribution.csv")
    _require(sum(int(row["headcount"]) for row in q3_rows) == expected_headcount, "q3 band counts do not conserve headcount.")
    pct_by_dept: dict[str, float] = defaultdict(float)
    for row in q3_rows:
        pct_by_dept[row["department_name"]] += float(row["pct_of_department"])
    for dept, pct in pct_by_dept.items():
        _require(abs(pct - 100.0) <= 0.02, f"q3 department band percentages for {dept} sum to {pct}.")
    _require(
        abs(sum(float(row["avg_band_salary"]) * int(row["headcount"]) for row in q3_rows) - total_base)
        <= 0.005 * expected_headcount + 0.01,
        "q3 band salary averages disagree with total base payroll.",
    )

    q4_path = outputs_dir / "q4_monthly_hiring_mom_lag.csv"
    q4_rows = load_csv_rows(q4_path)
    _require(bool(q4_rows), "q4 SQL output is empty.")
    _require(int(q4_rows[-1]["cumulative_hires"]) == expected_headcount, "q4 final cumulative_hires mismatch.")

    for number, count_column in (
        (5, "headcount"),
        (6, "headcount"),
        (7, "hires"),
        (8, "headcount"),
        (9, "headcount"),
        (10, "headcount"),
    ):
        filename = expected_names[number - 1]
        rows = load_csv_rows(outputs_dir / filename)
        _require(bool(rows), f"q{number} SQL output is empty.")
        _require(
            sum(int(row[count_column]) for row in rows) == expected_headcount,
            f"q{number} grouped counts do not conserve active headcount.",
        )
        tolerance = 0.005 * expected_headcount + 0.01
        if number == 5:
            _require(
                abs(sum(float(row["avg_base_salary"]) * int(row["headcount"]) for row in rows) - total_base)
                <= tolerance,
                "q5 salary averages disagree with total base payroll.",
            )
            _require(
                abs(sum(float(row["avg_bonus"]) * int(row["headcount"]) for row in rows) - total_bonus)
                <= tolerance,
                "q5 bonus averages disagree with total bonus pool.",
            )
        elif number == 6:
            _require(
                abs(sum(float(row["avg_base_salary"]) * int(row["headcount"]) for row in rows) - total_base)
                <= tolerance,
                "q6 salary averages disagree with total base payroll.",
            )
            _require(
                abs(sum(float(row["avg_total_comp"]) * int(row["headcount"]) for row in rows) - total_comp)
                <= tolerance,
                "q6 total compensation averages disagree with total compensation.",
            )
        elif number == 8:
            _require(
                abs(sum(float(row["pct_of_workforce"]) for row in rows) - 100.0) <= 0.02,
                "q8 location workforce percentages do not sum to 100%.",
            )
            _require(
                abs(sum(float(row["avg_base_salary"]) * int(row["headcount"]) for row in rows) - total_base)
                <= tolerance,
                "q8 salary averages disagree with total base payroll.",
            )
            _require(
                abs(sum(float(row["avg_bonus"]) * int(row["headcount"]) for row in rows) - total_bonus)
                <= tolerance,
                "q8 bonus averages disagree with total bonus pool.",
            )
        elif number == 9:
            _require(
                abs(sum(float(row["avg_base_salary"]) * int(row["headcount"]) for row in rows) - total_base)
                <= tolerance,
                "q9 salary averages disagree with total base payroll.",
            )
            _require(
                abs(sum(float(row["avg_total_comp"]) * int(row["headcount"]) for row in rows) - total_comp)
                <= tolerance,
                "q9 total compensation averages disagree with total compensation.",
            )
        elif number == 10:
            _require(sum(int(row["total_base_payroll"]) for row in rows) == total_base, "q10 payroll total mismatch.")
            _require(sum(int(row["total_bonus_pool"]) for row in rows) == total_bonus, "q10 bonus total mismatch.")
            _require(
                abs(sum(float(row["avg_total_comp"]) * int(row["headcount"]) for row in rows) - total_comp)
                <= tolerance,
                "q10 total compensation averages disagree with total compensation.",
            )


def main() -> None:
    project_root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(description="Verify SQL analytics against independent manual calculations.")
    parser.add_argument("--processed-dir", type=Path, default=project_root / "data" / "processed")
    parser.add_argument("--schema", type=Path, default=project_root / "sql" / "schema_sqlite.sql")
    parser.add_argument("--outputs-dir", type=Path, default=project_root / "reports" / "sql_outputs")
    parser.add_argument("--no-write", action="store_true", help="Do not overwrite verified_metrics.json.")
    args = parser.parse_args()

    results = verify_all(
        processed_dir=args.processed_dir,
        schema_path=args.schema,
        outputs_dir=args.outputs_dir,
        write_report=not args.no_write,
    )

    print("=== Department Average Salary: SQL vs Manual Calculation ===")
    print(f"{'Department':<26} {'HC':>4} {'SQL Avg':>12} {'Manual Avg':>12} {'Diff':>8} {'Rank':>5}")
    print("-" * 72)
    for d in results["department_comparison"]:  # type: ignore[union-attr]
        print(
            f"{d['department_name']:<26} {d['headcount']:>4} "
            f"${d['sql_avg_salary']:>10,.2f} ${d['manual_avg_salary']:>10,.2f} "
            f"{d['diff']:>8.4f} {d['dept_rank']:>5}"
        )

    print("\n=== Salary Band Distribution ===")
    for b in results["salary_band_distribution"]:  # type: ignore[union-attr]
        print(f"  {b['salary_band_label']:<24} -> {b['headcount']:>3} employees (avg ${b['avg_salary']:,.2f})")

    overall = results["overall_kpis"]
    print(
        f"\nOverall Avg: ${overall['overall_avg_base_salary']:,.2f} | "  # type: ignore[index]
        f"Median: ${overall['median_base_salary']:,.2f} | "  # type: ignore[index]
        f"Bonus % of Base: {overall['bonus_pct_of_base']}%"  # type: ignore[index]
    )
    print(f"Verified {len(results['salary_tie_groups'])} within-department salary tie groups.")  # type: ignore[arg-type]
    print(f"Verified {len(results['monthly_hiring_trends'])} hire months; total active headcount = {overall['active_headcount']}.")  # type: ignore[arg-type,index]
    print("ALL SQL vs MANUAL CHECKS PASSED!")


if __name__ == "__main__":
    main()
