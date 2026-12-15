"""Streamlit Interactive Dashboard for Salary & Hiring Trends by Department.

Run locally:
    streamlit run app/streamlit_app.py
"""

from __future__ import annotations

from pathlib import Path
import pandas as pd
import streamlit as st

st.set_page_config(
    page_title="Salary & Hiring Trends by Department",
    page_icon="📊",
    layout="wide",
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CLEAN_FACT_PATH = PROJECT_ROOT / "data" / "clean" / "hr_salaries_clean.csv"
DQ_LOG_PATH = PROJECT_ROOT / "data" / "clean" / "data_quality_log.csv"


@st.cache_data
def load_data() -> pd.DataFrame:
    df = pd.read_csv(CLEAN_FACT_PATH)
    df["hire_year"] = df["hire_date"].str.slice(0, 4)
    return df


df = load_data()

st.title("Salary and Hiring Trends by Department (HR & Education)")
st.caption(
    "Data Source: Cleaned HR & Education Salary Dataset (`data/clean/hr_salaries_clean.csv`, "
    "200 validated active employees as of 2026-12-15; 16 duplicate/future-dated rows quarantined)."
)

# -----------------------------------------------------------------------------
# Sidebar Filters
# -----------------------------------------------------------------------------
st.sidebar.header("Dashboard Filters")
selected_depts = st.sidebar.multiselect(
    "Department",
    options=sorted(df["department_name"].unique()),
    default=sorted(df["department_name"].unique()),
)
selected_levels = st.sidebar.multiselect(
    "Job Level",
    options=["Junior", "Mid", "Senior", "Lead", "Director"],
    default=["Junior", "Mid", "Senior", "Lead", "Director"],
)
selected_types = st.sidebar.multiselect(
    "Employment Type",
    options=sorted(df["employment_type"].unique()),
    default=sorted(df["employment_type"].unique()),
)
selected_years = st.sidebar.multiselect(
    "Hire Year",
    options=sorted(df["hire_year"].unique()),
    default=sorted(df["hire_year"].unique()),
)

filtered = df[
    df["department_name"].isin(selected_depts)
    & df["job_level"].isin(selected_levels)
    & df["employment_type"].isin(selected_types)
    & df["hire_year"].isin(selected_years)
].copy()

if filtered.empty:
    st.warning("No records match the current filter selection. Adjust sidebar filters.")
    st.stop()

# -----------------------------------------------------------------------------
# 4 KPI Tiles
# -----------------------------------------------------------------------------
k1, k2, k3, k4 = st.columns(4)
k1.metric("Active Headcount", f"{len(filtered):,}")
k2.metric("Avg Base Salary", f"${filtered['base_salary'].mean():,.2f}")
k3.metric("Total Base Payroll", f"${filtered['base_salary'].sum():,.0f}")
k4.metric("Median Base Salary", f"${filtered['base_salary'].median():,.0f}")

# -----------------------------------------------------------------------------
# 3 Interactive Charts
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
# RANK vs DENSE_RANK Table & Data Quality Log Expander
# -----------------------------------------------------------------------------
with st.expander("Inspect Within-Department Salary Ranks (RANK vs DENSE_RANK) & DQ Log"):
    ranked = filtered.copy()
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
    st.dataframe(
        ranked[
            [
                "department_name",
                "employee_id",
                "full_name",
                "job_title",
                "base_salary",
                "dept_salary_rank",
                "dept_salary_dense_rank",
            ]
        ].sort_values(["department_name", "dept_salary_rank", "employee_id"]),
        use_container_width=True,
    )
    if DQ_LOG_PATH.exists():
        st.markdown("**Data-Quality Remediation Log (`data_quality_log.csv`)**")
        st.dataframe(pd.read_csv(DQ_LOG_PATH), use_container_width=True)
