"""Streamlit Interactive Dashboard for Salary & Hiring Trends by Department.

Run locally:
    streamlit run app/streamlit_app.py
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import streamlit as st

from csv_safety import spreadsheet_safe_cell
from dashboard_logic import (
    JOB_LEVEL_ORDER,
    compute_department_rankings,
    compute_kpi_snapshot,
    filter_employees,
)

st.set_page_config(
    page_title="Salary & Hiring Trends by Department",
    page_icon="📊",
    layout="wide",
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CLEAN_FACT_PATH = PROJECT_ROOT / "data" / "clean" / "hr_salaries_clean.csv"
DQ_LOG_PATH = PROJECT_ROOT / "data" / "clean" / "data_quality_log.csv"
QUARANTINE_PATH = PROJECT_ROOT / "data" / "clean" / "data_quality_quarantine.csv"
SUMMARY_PATH = PROJECT_ROOT / "data" / "clean" / "cleaning_summary.json"


@st.cache_data
def load_data(modified_at: int) -> pd.DataFrame:
    if not CLEAN_FACT_PATH.exists():
        raise FileNotFoundError(
            f"Cleaned dataset missing at {CLEAN_FACT_PATH}. Run `python scripts/clean_hr_data.py` first."
        )
    df = pd.read_csv(CLEAN_FACT_PATH)
    df["hire_year"] = df["hire_date"].astype(str).str.slice(0, 4)
    return df


@st.cache_data
def _load_optional_csv(path: Path, modified_at: int) -> pd.DataFrame:
    return pd.read_csv(path)


def load_optional_csv(path: Path) -> pd.DataFrame | None:
    """Load an optional CSV and invalidate its cache when the file changes."""
    if not path.exists():
        return None
    return _load_optional_csv(path, path.stat().st_mtime_ns)


@st.cache_data
def load_as_of_date(modified_at: int) -> str:
    """Read the cutoff associated with the currently cleaned dataset."""
    if not SUMMARY_PATH.exists():
        return "unknown"
    try:
        return str(json.loads(SUMMARY_PATH.read_text(encoding="utf-8"))["as_of_date"])
    except (json.JSONDecodeError, KeyError, TypeError):
        return "unknown"


try:
    df = load_data(CLEAN_FACT_PATH.stat().st_mtime_ns if CLEAN_FACT_PATH.exists() else 0)
except FileNotFoundError as exc:
    st.error(str(exc))
    st.stop()

st.title("Salary and Hiring Trends by Department (HR & Education)")
st.caption(
    f"Data Source: Cleaned HR & Education Salary Dataset (`data/clean/hr_salaries_clean.csv`, "
    f"{len(df):,} validated active employees as of "
    f"{load_as_of_date(SUMMARY_PATH.stat().st_mtime_ns if SUMMARY_PATH.exists() else 0)}; "
    "duplicate and future-dated rows quarantined)."
)

# -----------------------------------------------------------------------------
# Sidebar Filters
# -----------------------------------------------------------------------------
st.sidebar.header("Dashboard Filters")
dept_options = sorted(df["department_name"].unique())
level_options = [lvl for lvl in JOB_LEVEL_ORDER if lvl in set(df["job_level"].unique())]
type_options = sorted(df["employment_type"].unique())
location_options = sorted(df["location"].unique())
edu_options = sorted(df["education_level"].unique())
year_options = sorted(df["hire_year"].unique())

selected_depts = st.sidebar.multiselect("Department", options=dept_options, default=dept_options)
selected_levels = st.sidebar.multiselect("Job Level", options=level_options, default=level_options)
selected_types = st.sidebar.multiselect("Employment Type", options=type_options, default=type_options)
selected_locations = st.sidebar.multiselect("Location", options=location_options, default=location_options)
selected_edu = st.sidebar.multiselect("Education Level", options=edu_options, default=edu_options)
selected_years = st.sidebar.multiselect("Hire Year", options=year_options, default=year_options)

filtered = filter_employees(
    df,
    departments=selected_depts,
    job_levels=selected_levels,
    employment_types=selected_types,
    hire_years=selected_years,
    locations=selected_locations,
    education_levels=selected_edu,
)

if filtered.empty:
    st.warning("No records match the current filter selection. Adjust sidebar filters.")
    st.stop()

# -----------------------------------------------------------------------------
# KPI Tiles
# -----------------------------------------------------------------------------
kpis = compute_kpi_snapshot(filtered)
k1, k2, k3, k4, k5 = st.columns(5)
k1.metric("Active Headcount", f"{kpis['headcount']:,}")
k2.metric("Avg Base Salary", f"${kpis['avg_base_salary']:,.2f}")
k3.metric("Median Base Salary", f"${kpis['median_base_salary']:,.0f}")
k4.metric("Total Base Payroll", f"${kpis['total_base_payroll']:,.0f}")
k5.metric("Bonus % of Base", f"{kpis['bonus_pct_of_base']:.2f}%")

# -----------------------------------------------------------------------------
# Interactive Charts
# -----------------------------------------------------------------------------
col_left, col_right = st.columns(2)

with col_left:
    st.subheader("1. Average Base Salary by Department")
    dept_avg = (
        filtered.groupby("department_name", as_index=False)["base_salary"]
        .mean()
        .sort_values("base_salary", ascending=False)
    )
    st.bar_chart(dept_avg.set_index("department_name")["base_salary"])

with col_right:
    st.subheader("2. Workforce by Salary Band")
    band_counts = (
        filtered.groupby(["salary_band_key", "salary_band_label"], as_index=False)
        .size()
        .sort_values("salary_band_key")
    )
    st.bar_chart(band_counts.set_index("salary_band_label")["size"])

st.subheader("3. Monthly Hiring Trend")
monthly_hires = (
    filtered.groupby("hire_year_month", as_index=False)
    .size()
    .sort_values("hire_year_month")
)
st.line_chart(monthly_hires.set_index("hire_year_month")["size"])

# -----------------------------------------------------------------------------
# Export, RANK vs DENSE_RANK Table & Data Quality Log Expander
# -----------------------------------------------------------------------------
download_df = filtered.copy()
for column in download_df.select_dtypes(include=["object", "string"]).columns:
    download_df[column] = download_df[column].map(spreadsheet_safe_cell)

st.download_button(
    label="Download Filtered Data (CSV)",
    data=download_df.to_csv(index=False).encode("utf-8"),
    file_name="hr_salaries_filtered.csv",
    mime="text/csv",
)

with st.expander("Inspect Within-Department Salary Ranks (RANK vs DENSE_RANK) & DQ Log"):
    ranked = compute_department_rankings(filtered)
    only_ties = st.checkbox("Show only rows where RANK differs from DENSE_RANK", value=False)
    display_df = ranked[ranked["tie_divergent"]] if only_ties else ranked
    st.dataframe(
        display_df[
            [
                "department_name",
                "employee_id",
                "full_name",
                "job_title",
                "location",
                "base_salary",
                "dept_salary_rank",
                "dept_salary_dense_rank",
            ]
        ],
        use_container_width=True,
    )
    dq_log_df = load_optional_csv(DQ_LOG_PATH)
    if dq_log_df is not None:
        st.markdown("**Data-Quality Remediation Log (`data_quality_log.csv`)**")
        st.dataframe(dq_log_df, use_container_width=True)
    quarantine_df = load_optional_csv(QUARANTINE_PATH)
    if quarantine_df is not None:
        st.markdown("**Quarantined Records Audit (`data_quality_quarantine.csv`)**")
        st.dataframe(quarantine_df, use_container_width=True)
