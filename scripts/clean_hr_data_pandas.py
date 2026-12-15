"""Pandas-based HR & Education salary cleaning pipeline (Google Colab & local).

Reads ``data/raw/hr_education_salaries_raw.csv``, applies the audited cleaning
rules without silently dropping any row, writes cleaned Star-Schema CSVs to
``data/clean/``, and logs row counts per rule in ``data/clean/data_quality_log.csv``.
"""

from __future__ import annotations

from pathlib import Path
import pandas as pd

AS_OF_DATE = pd.Timestamp("2026-12-15")

DEPARTMENT_METADATA = {
    "Academic Instruction": (1, "DEPT-101", "Academic"),
    "Educational Technology": (2, "DEPT-102", "Technology"),
    "Institutional Research": (3, "DEPT-103", "Analytics"),
    "Student Services": (4, "DEPT-104", "Operations"),
    "Finance & Grants": (5, "DEPT-105", "Administration"),
    "Human Resources": (6, "DEPT-106", "Administration"),
}

SALARY_BANDS = [
    (1, "Band 1: < $60k", 0, 59999, 1),
    (2, "Band 2: $60k - $84.9k", 60000, 84999, 2),
    (3, "Band 3: $85k - $109.9k", 85000, 109999, 3),
    (4, "Band 4: $110k - $134.9k", 110000, 134999, 4),
    (5, "Band 5: >= $135k", 135000, None, 5),
]


def _band_for_salary(salary: int) -> tuple[int, str]:
    for band_key, label, low, high, _ in SALARY_BANDS:
        if salary >= low and (high is None or salary <= high):
            return band_key, label
    raise ValueError(f"Invalid salary: {salary}")


def run_pandas_cleaning(raw_path: Path, clean_dir: Path) -> pd.DataFrame:
    """Clean raw HR dataset using pandas and emit data_quality_log.csv."""
    df = pd.read_csv(raw_path, keep_default_na=False)
    dq_log: list[dict[str, object]] = []
    quarantine_frames: list[pd.DataFrame] = []

    # Rule 1: Normalize department whitespace/casing (e.g., '  human resources ' -> 'Human Resources')
    raw_dept = df["department_name"].copy()
    canon_map = {k.lower(): k for k in DEPARTMENT_METADATA}
    cleaned_dept = df["department_name"].str.strip().str.replace(r"\s+", " ", regex=True)
    df["department_name"] = cleaned_dept.str.lower().map(canon_map).fillna(cleaned_dept.str.title())
    dept_changed = int((raw_dept != df["department_name"]).sum())
    dq_log.append({
        "issue": "DEPARTMENT_CASING_WHITESPACE",
        "rule_applied": "Trim whitespace and map department_name to canonical Title Case.",
        "rows_affected": dept_changed,
    })

    # Rule 2: Impute blank education_level as 'Unspecified'
    df["education_level"] = df["education_level"].astype(str).str.strip()
    blank_edu_mask = df["education_level"] == ""
    df.loc[blank_edu_mask, "education_level"] = "Unspecified"
    dq_log.append({
        "issue": "MISSING_EDUCATION_LEVEL",
        "rule_applied": "Impute blank education_level values with 'Unspecified'.",
        "rows_affected": int(blank_edu_mask.sum()),
    })

    # Normalize IDs, numeric types, and timestamps
    df["employee_id"] = df["employee_id"].str.strip().str.upper()
    df["full_name"] = df["full_name"].str.strip().str.replace(r"\s+", " ", regex=True)
    df["base_salary"] = pd.to_numeric(df["base_salary"], errors="raise").astype(int)
    df["bonus"] = pd.to_numeric(df["bonus"], errors="raise").astype(int)
    df["hire_date_dt"] = pd.to_datetime(df["hire_date"])
    df["updated_dt"] = pd.to_datetime(df["record_updated_at"])

    # Rule 3a & 3b: Deduplicate employee_id (exact vs conflicting)
    df = df.sort_values(["employee_id", "updated_dt", "base_salary"], ascending=[True, False, False])
    exact_dup_mask = df.duplicated(
        subset=["employee_id", "full_name", "department_name", "job_title", "hire_date", "base_salary", "bonus", "record_updated_at"],
        keep="first",
    )
    exact_dups = df[exact_dup_mask].copy()
    exact_dups["issue_code"] = "EXACT_DUPLICATE_EMPLOYEE_ID"
    exact_dups["resolution_note"] = "Exact duplicate employee_id removed."
    quarantine_frames.append(exact_dups)

    df_no_exact = df[~exact_dup_mask].copy()
    conflict_dup_mask = df_no_exact.duplicated(subset=["employee_id"], keep="first")
    conflict_dups = df_no_exact[conflict_dup_mask].copy()
    conflict_dups["issue_code"] = "CONFLICTING_DUPLICATE_EMPLOYEE_ID"
    conflict_dups["resolution_note"] = "Superseded by newer record_updated_at."
    quarantine_frames.append(conflict_dups)

    dq_log.append({
        "issue": "EXACT_DUPLICATE_EMPLOYEE_ID",
        "rule_applied": "Retain one canonical record per exact duplicate employee_id and quarantine extras.",
        "rows_affected": len(exact_dups),
    })
    dq_log.append({
        "issue": "CONFLICTING_DUPLICATE_EMPLOYEE_ID",
        "rule_applied": "Keep row with latest record_updated_at (tie-break base_salary DESC) and quarantine stale rows.",
        "rows_affected": len(conflict_dups),
    })

    df_dedup = df_no_exact[~conflict_dup_mask].copy()

    # Rule 4: Quarantine future hire dates (> AS_OF_DATE)
    future_mask = df_dedup["hire_date_dt"] > AS_OF_DATE
    future_rows = df_dedup[future_mask].copy()
    future_rows["issue_code"] = "FUTURE_HIRE_DATE"
    future_rows["resolution_note"] = f"hire_date exceeds {AS_OF_DATE.date()}."
    quarantine_frames.append(future_rows)
    dq_log.append({
        "issue": "FUTURE_HIRE_DATE",
        "rule_applied": f"Quarantine rows with hire_date > {AS_OF_DATE.date()} from active payroll and historical trends.",
        "rows_affected": len(future_rows),
    })

    # Rule 5: Quarantine invalid compensation
    valid_df = df_dedup[~future_mask].copy()
    invalid_mask = (valid_df["base_salary"] <= 0) | (valid_df["bonus"] < 0)
    invalid_rows = valid_df[invalid_mask].copy()
    invalid_rows["issue_code"] = "INVALID_COMPENSATION"
    invalid_rows["resolution_note"] = "base_salary must be > 0 and bonus >= 0."
    quarantine_frames.append(invalid_rows)
    dq_log.append({
        "issue": "INVALID_COMPENSATION",
        "rule_applied": "Quarantine rows where base_salary <= 0 or bonus < 0.",
        "rows_affected": len(invalid_rows),
    })

    clean_df = valid_df[~invalid_mask].copy()

    # Derive Star-Schema columns
    clean_df["department_key"] = clean_df["department_name"].map(lambda d: DEPARTMENT_METADATA[d][0])
    clean_df["department_code"] = clean_df["department_name"].map(lambda d: DEPARTMENT_METADATA[d][1])
    clean_df["department_group"] = clean_df["department_name"].map(lambda d: DEPARTMENT_METADATA[d][2])
    clean_df["hire_date_key"] = clean_df["hire_date_dt"].dt.strftime("%Y%m%d").astype(int)
    clean_df["hire_year_month"] = clean_df["hire_date_dt"].dt.strftime("%Y-%m")
    clean_df["total_compensation"] = clean_df["base_salary"] + clean_df["bonus"]

    band_pairs = clean_df["base_salary"].map(_band_for_salary)
    clean_df["salary_band_key"] = [p[0] for p in band_pairs]
    clean_df["salary_band_label"] = [p[1] for p in band_pairs]

    clean_df = clean_df.sort_values(["department_key", "base_salary", "employee_id"], ascending=[True, False, True]).reset_index(drop=True)

    clean_dir.mkdir(parents=True, exist_ok=True)
    clean_export_cols = [
        "employee_id", "full_name", "department_key", "department_code",
        "department_name", "department_group", "job_title", "job_level",
        "education_level", "employment_type", "location", "hire_date",
        "hire_date_key", "hire_year_month", "base_salary", "bonus",
        "total_compensation", "salary_band_key", "salary_band_label",
        "record_updated_at",
    ]
    clean_df[clean_export_cols].to_csv(clean_dir / "hr_salaries_clean.csv", index=False)

    # Export Star-Schema tables
    pd.DataFrame([
        {"department_key": v[0], "department_code": v[1], "department_name": k, "department_group": v[2]}
        for k, v in sorted(DEPARTMENT_METADATA.items(), key=lambda x: x[1][0])
    ]).to_csv(clean_dir / "dim_department.csv", index=False)

    pd.DataFrame([
        {"salary_band_key": b[0], "salary_band_label": b[1], "min_salary": b[2], "max_salary": "" if b[3] is None else b[3], "band_sort_order": b[4]}
        for b in SALARY_BANDS
    ]).to_csv(clean_dir / "dim_salary_band.csv", index=False)

    unique_dates = clean_df[["hire_date_dt", "hire_date"]].drop_duplicates().sort_values("hire_date_dt")
    pd.DataFrame({
        "date_key": unique_dates["hire_date_dt"].dt.strftime("%Y%m%d").astype(int),
        "full_date": unique_dates["hire_date"],
        "year_num": unique_dates["hire_date_dt"].dt.year,
        "quarter_num": unique_dates["hire_date_dt"].dt.quarter,
        "quarter_label": unique_dates["hire_date_dt"].dt.year.astype(str) + "-Q" + unique_dates["hire_date_dt"].dt.quarter.astype(str),
        "month_num": unique_dates["hire_date_dt"].dt.month,
        "month_name": unique_dates["hire_date_dt"].dt.month_name(),
        "month_short": unique_dates["hire_date_dt"].dt.strftime("%b"),
        "year_month": unique_dates["hire_date_dt"].dt.strftime("%Y-%m"),
    }).to_csv(clean_dir / "dim_date.csv", index=False)

    fact_df = clean_df.copy()
    fact_df.insert(0, "employee_key", range(1, len(fact_df) + 1))
    fact_cols = [
        "employee_key", "employee_id", "full_name", "department_key",
        "salary_band_key", "hire_date_key", "hire_date", "job_title",
        "job_level", "education_level", "employment_type", "location",
        "base_salary", "bonus", "total_compensation",
    ]
    fact_df[fact_cols].to_csv(clean_dir / "fact_employee_compensation.csv", index=False)

    quarantine_df = pd.concat(quarantine_frames, ignore_index=True)
    q_cols = [
        "employee_id", "full_name", "department_name", "job_title", "job_level",
        "education_level", "employment_type", "location", "hire_date",
        "base_salary", "bonus", "record_updated_at", "issue_code", "resolution_note",
    ]
    quarantine_df[q_cols].to_csv(clean_dir / "data_quality_quarantine.csv", index=False)
    pd.DataFrame(dq_log).to_csv(clean_dir / "data_quality_log.csv", index=False)
    return clean_df


if __name__ == "__main__":
    root = Path(__file__).resolve().parent.parent
    out = run_pandas_cleaning(root / "data" / "raw" / "hr_education_salaries_raw.csv", root / "data" / "clean")
    print(f"Pandas cleaning complete: {len(out)} active records written to data/clean/")
