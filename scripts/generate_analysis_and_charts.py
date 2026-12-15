"""Compute executive KPIs into reports/kpis.json and export 4 PNG charts
into reports/charts/ with explicit titles, axis labels, and assumptions.

Assumptions (P9):
- AS_OF_DATE = 2026-12-15: employees with hire_date > 2026-12-15 are pending offers
  and excluded from active payroll, average salary, and historical monthly hiring trends.
- Conflicting duplicate employee_id records are resolved in favor of the latest
  record_updated_at timestamp.
- All monetary figures are annualized USD base salary and bonus.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


def build_kpis_json(processed_dir: Path, reports_dir: Path) -> Path:
    """Combine cleaning_summary.json and verified_metrics.json into reports/kpis.json."""
    cleaning = json.loads((processed_dir / "cleaning_summary.json").read_text(encoding="utf-8"))
    verified = json.loads((processed_dir / "verified_metrics.json").read_text(encoding="utf-8"))

    # Add peak hiring month and salary_tie_group_count for convenient reporting
    monthly = verified["monthly_hiring_trends"]
    peak_month = max(monthly, key=lambda m: m["monthly_hires"])
    overall = dict(verified["overall_kpis"])
    overall["salary_tie_group_count"] = len(verified["salary_tie_groups"])
    overall["peak_hire_month"] = peak_month["hire_month"]
    overall["peak_month_hires"] = peak_month["monthly_hires"]
    overall["highest_paying_department"] = verified["department_comparison"][0]["department_name"]
    overall["lowest_paying_department"] = verified["department_comparison"][-1]["department_name"]

    kpis_payload = {
        "assumptions": [
            "Reference cutoff as_of_date = 2026-12-15; future hire dates excluded from active metrics.",
            "Conflicting duplicate employee_id records resolved by latest record_updated_at.",
            "Salaries are annualized USD base compensation; total_compensation = base_salary + bonus.",
        ],
        "overall_kpis": overall,
        "data_quality": cleaning,
        "department_comparison": verified["department_comparison"],
        "salary_band_distribution": verified["salary_band_distribution"],
        "monthly_hiring_trends": monthly,
    }

    reports_dir.mkdir(parents=True, exist_ok=True)
    out_path = reports_dir / "kpis.json"
    out_path.write_text(json.dumps(kpis_payload, indent=2), encoding="utf-8")
    return out_path


def render_charts_matplotlib(kpis_path: Path, charts_dir: Path) -> bool:
    """Render the 4 PNG charts with matplotlib if installed (e.g. Google Colab)."""
    try:
        import matplotlib.pyplot as plt  # type: ignore
    except ImportError:
        return False

    data = json.loads(kpis_path.read_text(encoding="utf-8"))
    charts_dir.mkdir(parents=True, exist_ok=True)

    # 1. Monthly Hiring Trend
    months = [m["hire_month"] for m in data["monthly_hiring_trends"]]
    hires = [m["monthly_hires"] for m in data["monthly_hiring_trends"]]
    fig, ax = plt.subplots(figsize=(11, 5.5))
    ax.bar(months, hires, color="#2563eb", alpha=0.82, label="Monthly Hires")
    ax.plot(months, hires, color="#d97706", marker="o", linewidth=2, markersize=4, label="Trend")
    ax.set_title("Monthly Hiring Trend (2024-01 to 2026-12)")
    ax.set_xlabel("Hire Month (YYYY-MM)")
    ax.set_ylabel("Monthly Hires (Count)")
    step = max(1, len(months) // 8)
    ax.set_xticks(range(0, len(months), step))
    ax.set_xticklabels([months[i] for i in range(0, len(months), step)], rotation=25)
    ax.grid(axis="y", linestyle="--", alpha=0.4)
    ax.legend()
    fig.tight_layout()
    fig.savefig(charts_dir / "01_monthly_hiring_trend.png", dpi=150)
    plt.close(fig)

    # 2. Average Base Salary by Department
    depts = list(reversed(data["department_comparison"]))
    fig, ax = plt.subplots(figsize=(10.5, 5.5))
    bars = ax.barh([d["department_name"] for d in depts], [d["sql_avg_salary"] for d in depts], color="#2563eb")
    org_avg = data["overall_kpis"]["overall_avg_base_salary"]
    ax.axvline(org_avg, color="#dc2626", linestyle="--", linewidth=1.8, label=f"Org Avg ${org_avg:,.0f}")
    ax.set_title("Average Base Salary by Department (Ranked)")
    ax.set_xlabel("Average Base Salary (USD)")
    ax.set_ylabel("Department")
    ax.bar_label(bars, fmt="$%.0f", padding=5)
    ax.set_xlim(0, max(d["sql_avg_salary"] for d in depts) * 1.18)
    ax.legend()
    fig.tight_layout()
    fig.savefig(charts_dir / "02_avg_salary_by_department.png", dpi=150)
    plt.close(fig)

    # 3. Salary Band Distribution
    bands = data["salary_band_distribution"]
    fig, ax = plt.subplots(figsize=(10, 5.5))
    bars = ax.bar([b["salary_band_label"] for b in bands], [b["headcount"] for b in bands], color="#0d9488")
    ax.set_title("Workforce Distribution by Salary Band")
    ax.set_xlabel("Standardized Salary Band")
    ax.set_ylabel("Employee Headcount")
    ax.bar_label(bars, padding=4)
    plt.xticks(rotation=15)
    ax.grid(axis="y", linestyle="--", alpha=0.4)
    fig.tight_layout()
    fig.savefig(charts_dir / "03_salary_band_distribution.png", dpi=150)
    plt.close(fig)

    # 4. Problem Area: DQ & Salary Ties
    dq = data["data_quality"]
    labels = [
        "Dept Casing Fixed",
        "Future Hire Dates",
        "Exact Duplicates",
        "Conflicting Duplicates",
        "Missing Education",
        "Salary Tie Groups",
    ]
    vals = [
        dq["department_casing_standardized"],
        dq["future_hires_quarantined"],
        dq["exact_duplicates_removed"],
        dq["conflicting_duplicates_superseded"],
        dq["missing_education_filled"],
        data["overall_kpis"]["salary_tie_group_count"],
    ]
    fig, ax = plt.subplots(figsize=(10.5, 5.5))
    bars = ax.barh(labels, vals, color="#7c3aed")
    ax.set_title("Problem Area Audit: Data-Quality Fixes & Salary Tie Groups")
    ax.set_xlabel("Rows / Groups Affected (Count)")
    ax.set_ylabel("Issue Category")
    ax.bar_label(bars, padding=5)
    fig.tight_layout()
    fig.savefig(charts_dir / "04_problem_area_dq_and_ties.png", dpi=150)
    plt.close(fig)
    return True


def main() -> None:
    root = Path(__file__).resolve().parent.parent
    kpis_path = build_kpis_json(root / "data" / "processed", root / "reports")
    charts_dir = root / "reports" / "charts"

    if render_charts_matplotlib(kpis_path, charts_dir):
        print(f"Generated {kpis_path} and 4 matplotlib PNG charts in {charts_dir}")
        return

    # Fallback on Windows without matplotlib: render crisp PNG charts via PowerShell System.Drawing
    if sys.platform.startswith("win"):
        ps_script = root / "scripts" / "render_charts_windows.ps1"
        subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ps_script), "-KpisJsonPath", str(kpis_path), "-OutDir", str(charts_dir)],
            check=True,
        )
        print(f"Generated {kpis_path} and 4 PNG charts via System.Drawing in {charts_dir}")
    else:
        raise RuntimeError("matplotlib is required on non-Windows platforms to render PNG charts.")


if __name__ == "__main__":
    main()
