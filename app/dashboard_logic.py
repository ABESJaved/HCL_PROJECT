"""Pure-Python filtering, KPI aggregation, and ranking helpers for the Streamlit dashboard.

Keeping analytics logic outside Streamlit UI calls makes it independently testable
without installing Streamlit or launching a browser session.
"""

from __future__ import annotations

from typing import Any

import pandas as pd

JOB_LEVEL_ORDER: tuple[str, ...] = ("Junior", "Mid", "Senior", "Lead", "Director")


def filter_employees(
    df: pd.DataFrame,
    departments: list[str] | None = None,
    job_levels: list[str] | None = None,
    employment_types: list[str] | None = None,
    hire_years: list[str] | None = None,
    locations: list[str] | None = None,
    education_levels: list[str] | None = None,
) -> pd.DataFrame:
    """Filter the cleaned HR DataFrame across optional multi-select dimensions."""
    mask = pd.Series(True, index=df.index)
    if departments is not None:
        mask &= df["department_name"].isin(departments)
    if job_levels is not None:
        mask &= df["job_level"].isin(job_levels)
    if employment_types is not None:
        mask &= df["employment_type"].isin(employment_types)
    if hire_years is not None:
        mask &= df["hire_year"].isin(hire_years)
    if locations is not None:
        mask &= df["location"].isin(locations)
    if education_levels is not None:
        mask &= df["education_level"].isin(education_levels)
    return df.loc[mask].copy()


def compute_kpi_snapshot(df: pd.DataFrame) -> dict[str, Any]:
    """Compute core compensation KPI tiles for the filtered dataset."""
    if df.empty:
        return {
            "headcount": 0,
            "avg_base_salary": 0.0,
            "median_base_salary": 0.0,
            "total_base_payroll": 0,
            "total_bonus_pool": 0,
            "total_compensation": 0,
            "bonus_pct_of_base": 0.0,
        }

    total_base = int(df["base_salary"].sum())
    total_bonus = int(df["bonus"].sum()) if "bonus" in df.columns else 0
    total_comp = int(df["total_compensation"].sum()) if "total_compensation" in df.columns else total_base + total_bonus
    return {
        "headcount": int(len(df)),
        "avg_base_salary": round(float(df["base_salary"].mean()), 2),
        "median_base_salary": round(float(df["base_salary"].median()), 2),
        "total_base_payroll": total_base,
        "total_bonus_pool": total_bonus,
        "total_compensation": total_comp,
        "bonus_pct_of_base": round(100.0 * total_bonus / total_base, 2) if total_base else 0.0,
    }


def compute_department_rankings(df: pd.DataFrame) -> pd.DataFrame:
    """Return within-department RANK (min/skip) and DENSE_RANK columns sorted cleanly."""
    if df.empty:
        return df.copy()

    ranked = df.copy()
    ranked["dept_salary_rank"] = (
        ranked.groupby("department_name")["base_salary"]
        .rank(method="min", ascending=False)
        .astype(int)
    )
    ranked["dept_salary_dense_rank"] = (
        ranked.groupby("department_name")["base_salary"]
        .rank(method="dense", ascending=False)
        .astype(int)
    )
    ranked["tie_divergent"] = ranked["dept_salary_rank"] != ranked["dept_salary_dense_rank"]
    return ranked.sort_values(["department_name", "dept_salary_rank", "employee_id"]).reset_index(drop=True)
