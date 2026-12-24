"""Verify key metrics documented in README.md and docs/*.md match generated artifacts."""

from __future__ import annotations

import sys
from pathlib import Path

from io_utils import load_csv_rows, load_json


def find_doc_discrepancies(project_root: Path) -> list[str]:
    """Return a list of documentation consistency issues, empty when all checks pass."""
    issues: list[str] = []
    kpis = load_json(project_root / "reports" / "kpis.json")
    dim_date_rows = load_csv_rows(project_root / "data" / "processed" / "dim_date.csv")
    clean_rows = load_csv_rows(project_root / "data" / "processed" / "hr_salaries_clean.csv")
    q_rows = load_csv_rows(project_root / "data" / "processed" / "data_quality_quarantine.csv")

    ov = kpis["overall_kpis"]
    expected_avg = f"${ov['overall_avg_base_salary']:,.2f}"
    expected_payroll = f"${ov['total_base_payroll']:,}"
    expected_comp = f"${ov['total_compensation']:,}"
    expected_dim_dates = str(len(dim_date_rows))

    # 1. Verify README contains exact headline KPIs
    readme = (project_root / "README.md").read_text(encoding="utf-8")
    for dept in kpis["department_comparison"]:
        expected_dept_avg = f"${dept['sql_avg_salary']:,.2f}"
        if expected_dept_avg not in readme:
            issues.append(f"README.md missing expected avg {expected_dept_avg} for {dept['department_name']}")

    # 2. Verify no stale dim_date count (185) remains in SRS / star-schema diagram
    for rel_path in ("docs/00_srs.md", "docs/02_star_schema_diagram.md"):
        content = (project_root / rel_path).read_text(encoding="utf-8")
        if "185" in content and expected_dim_dates != "185":
            issues.append(f"{rel_path} references stale dim_date count '185' (actual is {expected_dim_dates})")

    # 3. Verify docs/04_insights_summary.md matches core KPIs
    insights = (project_root / "docs" / "04_insights_summary.md").read_text(encoding="utf-8")
    for label, token in (
        ("overall_avg_base_salary", expected_avg),
        ("total_base_payroll", expected_payroll),
        ("total_compensation", expected_comp),
    ):
        if token not in insights:
            issues.append(f"docs/04_insights_summary.md missing {label} value {token}")

    # 4. Verify headcount conservation and SQL output coverage
    if len(clean_rows) != ov["active_headcount"]:
        issues.append(f"kpis.json active_headcount ({ov['active_headcount']}) != clean CSV ({len(clean_rows)})")
    if len(q_rows) != kpis["data_quality"]["quarantined_row_count"]:
        issues.append("kpis.json quarantined_row_count disagrees with data_quality_quarantine.csv")

    sql_outputs = list((project_root / "reports" / "sql_outputs").glob("q*.csv"))
    if len(sql_outputs) != 10:
        issues.append(f"Expected 10 exported SQL query CSVs in reports/sql_outputs/, found {len(sql_outputs)}")

    if f"{len(sql_outputs)} Business-Question SQL Queries" not in readme:
        issues.append(f"README.md query count does not match {len(sql_outputs)} exported SQL outputs")
    if f"{len(sql_outputs)} SQL analytical queries" not in readme:
        issues.append(f"README.md project overview does not mention {len(sql_outputs)} SQL analytical queries")

    return issues


def main() -> None:
    root = Path(__file__).resolve().parent.parent
    issues = find_doc_discrepancies(root)
    if issues:
        for issue in issues:
            print(f"ISSUE: {issue}", file=sys.stderr)
        sys.exit(1)
    print("Documentation metrics are in sync with verified artifacts.")


if __name__ == "__main__":
    main()
