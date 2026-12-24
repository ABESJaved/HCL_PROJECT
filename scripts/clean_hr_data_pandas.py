"""Pandas-based HR & Education salary cleaning pipeline (Google Colab & local).

Reads ``data/raw/hr_education_salaries_raw.csv``, applies the audited cleaning
rules without silently dropping any row, writes cleaned Star-Schema CSVs to
``data/clean/``, and logs row counts per rule in ``data/clean/data_quality_log.csv``
and ``data/clean/cleaning_summary.json``.
"""

from __future__ import annotations

import argparse
import json
from datetime import date
from pathlib import Path

import pandas as pd

from hr_config import (
    BUSINESS_SIGNATURE_COLUMNS,
    CANONICAL_DEPARTMENT_NAMES,
    CLEAN_EXPORT_COLUMNS,
    DEFAULT_AS_OF_DATE,
    DEPARTMENT_METADATA,
    FACT_EXPORT_COLUMNS,
    QUARANTINE_EXPORT_COLUMNS,
    REQUIRED_RAW_COLUMNS,
    SALARY_BANDS,
    assign_salary_band,
)
from io_utils import validate_required_columns

AS_OF_DATE = pd.Timestamp(DEFAULT_AS_OF_DATE)


def run_pandas_cleaning(
    raw_path: Path,
    clean_dir: Path,
    as_of_date: date = DEFAULT_AS_OF_DATE,
) -> pd.DataFrame:
    """Clean raw HR dataset using pandas and emit Star-Schema CSVs + DQ logs."""
    as_of_ts = pd.Timestamp(as_of_date)
    df = pd.read_csv(raw_path, keep_default_na=False)
    validate_required_columns(list(df.columns), REQUIRED_RAW_COLUMNS, context=str(raw_path))

    dq_log: list[dict[str, object]] = []
    quarantine_frames: list[pd.DataFrame] = []

    # Rule 1: Normalize department whitespace/casing (e.g., '  human resources ' -> 'Human Resources')
    raw_dept = df["department_name"].copy()
    cleaned_dept = df["department_name"].astype(str).str.strip().str.replace(r"\s+", " ", regex=True)
    df["department_name"] = cleaned_dept.str.lower().map(CANONICAL_DEPARTMENT_NAMES).fillna(cleaned_dept.str.title())
    dept_changed = int((raw_dept != df["department_name"]).sum())
    dq_log.append({
        "issue": "DEPARTMENT_CASING_WHITESPACE",
        "rule_applied": "Trim whitespace and map department_name to canonical Title Case.",
        "rows_affected": dept_changed,
    })

    # Rule 2: Impute blank education_level as 'Unspecified'
    df["education_level"] = df["education_level"].astype(str).str.strip()
    blank_edu_mask = df["education_level"] == ""
    missing_edu_count = int(blank_edu_mask.sum())
    df.loc[blank_edu_mask, "education_level"] = "Unspecified"
    dq_log.append({
        "issue": "MISSING_EDUCATION_LEVEL",
        "rule_applied": "Impute blank education_level values with 'Unspecified'.",
        "rows_affected": missing_edu_count,
    })

    # Normalize IDs, text fields, numeric types, and timestamps
    df["employee_id"] = df["employee_id"].astype(str).str.strip().str.upper()
    df["full_name"] = df["full_name"].astype(str).str.strip().str.replace(r"\s+", " ", regex=True)
    df["job_title"] = df["job_title"].astype(str).str.strip().str.replace(r"\s+", " ", regex=True)
    df["job_level"] = df["job_level"].astype(str).str.strip()
    df["employment_type"] = df["employment_type"].astype(str).str.strip()
    df["location"] = df["location"].astype(str).str.strip()
    df["base_salary"] = pd.to_numeric(df["base_salary"], errors="raise").astype(int)
    df["bonus"] = pd.to_numeric(df["bonus"], errors="raise").astype(int)
    df["hire_date_dt"] = pd.to_datetime(df["hire_date"])
    df["updated_dt"] = pd.to_datetime(df["record_updated_at"])

    # Rule 3a & 3b: Deduplicate employee_id across ALL business columns + record_updated_at
    df = df.sort_values(["employee_id", "updated_dt", "base_salary"], ascending=[True, False, False])
    exact_dup_subset = list(BUSINESS_SIGNATURE_COLUMNS) + ["record_updated_at"]
    exact_dup_mask = df.duplicated(subset=exact_dup_subset, keep="first")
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

    # Rule 4: Quarantine future hire dates (> as_of_date)
    future_mask = df_dedup["hire_date_dt"] > as_of_ts
    future_rows = df_dedup[future_mask].copy()
    future_rows["issue_code"] = "FUTURE_HIRE_DATE"
    future_rows["resolution_note"] = f"hire_date exceeds {as_of_date.isoformat()}."
    quarantine_frames.append(future_rows)
    dq_log.append({
        "issue": "FUTURE_HIRE_DATE",
        "rule_applied": f"Quarantine rows with hire_date > {as_of_date.isoformat()} from active payroll and historical trends.",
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
    clean_df["department_key"] = clean_df["department_name"].str.lower().map(lambda d: DEPARTMENT_METADATA[d][0])
    clean_df["department_code"] = clean_df["department_name"].str.lower().map(lambda d: DEPARTMENT_METADATA[d][1])
    clean_df["department_group"] = clean_df["department_name"].str.lower().map(lambda d: DEPARTMENT_METADATA[d][2])
    clean_df["hire_date_key"] = clean_df["hire_date_dt"].dt.strftime("%Y%m%d").astype(int)
    clean_df["hire_year_month"] = clean_df["hire_date_dt"].dt.strftime("%Y-%m")
    clean_df["total_compensation"] = clean_df["base_salary"] + clean_df["bonus"]

    band_pairs = clean_df["base_salary"].map(assign_salary_band)
    clean_df["salary_band_key"] = [p[0] for p in band_pairs]
    clean_df["salary_band_label"] = [p[1] for p in band_pairs]

    clean_df = clean_df.sort_values(
        ["department_key", "base_salary", "employee_id"],
        ascending=[True, False, True],
    ).reset_index(drop=True)

    clean_dir.mkdir(parents=True, exist_ok=True)
    clean_df[list(CLEAN_EXPORT_COLUMNS)].to_csv(clean_dir / "hr_salaries_clean.csv", index=False)

    # Export Star-Schema tables
    pd.DataFrame([
        {
            "department_key": meta[0],
            "department_code": meta[1],
            "department_name": CANONICAL_DEPARTMENT_NAMES[key],
            "department_group": meta[2],
        }
        for key, meta in sorted(DEPARTMENT_METADATA.items(), key=lambda x: x[1][0])
    ]).to_csv(clean_dir / "dim_department.csv", index=False)

    pd.DataFrame([
        {
            "salary_band_key": b[0],
            "salary_band_label": b[1],
            "min_salary": b[2],
            "max_salary": "" if b[3] is None else b[3],
            "band_sort_order": b[4],
        }
        for b in SALARY_BANDS
    ]).to_csv(clean_dir / "dim_salary_band.csv", index=False)

    unique_dates = clean_df[["hire_date_dt", "hire_date"]].drop_duplicates().sort_values("hire_date_dt")
    pd.DataFrame({
        "date_key": unique_dates["hire_date_dt"].dt.strftime("%Y%m%d").astype(int),
        "full_date": unique_dates["hire_date"],
        "year_num": unique_dates["hire_date_dt"].dt.year,
        "quarter_num": unique_dates["hire_date_dt"].dt.quarter,
        "quarter_label": (
            unique_dates["hire_date_dt"].dt.year.astype(str)
            + "-Q"
            + unique_dates["hire_date_dt"].dt.quarter.astype(str)
        ),
        "month_num": unique_dates["hire_date_dt"].dt.month,
        "month_name": unique_dates["hire_date_dt"].dt.month_name(),
        "month_short": unique_dates["hire_date_dt"].dt.strftime("%b"),
        "year_month": unique_dates["hire_date_dt"].dt.strftime("%Y-%m"),
    }).to_csv(clean_dir / "dim_date.csv", index=False)

    fact_df = clean_df.copy()
    fact_df.insert(0, "employee_key", range(1, len(fact_df) + 1))
    fact_df[list(FACT_EXPORT_COLUMNS)].to_csv(clean_dir / "fact_employee_compensation.csv", index=False)

    quarantine_df = pd.concat(quarantine_frames, ignore_index=True)
    quarantine_df[list(QUARANTINE_EXPORT_COLUMNS)].to_csv(clean_dir / "data_quality_quarantine.csv", index=False)
    pd.DataFrame(dq_log).to_csv(clean_dir / "data_quality_log.csv", index=False)

    summary = {
        "raw_row_count": len(df),
        "clean_row_count": len(clean_df),
        "quarantined_row_count": len(quarantine_df),
        "exact_duplicates_removed": len(exact_dups),
        "conflicting_duplicates_superseded": len(conflict_dups),
        "future_hires_quarantined": len(future_rows),
        "invalid_compensation_quarantined": len(invalid_rows),
        "department_casing_standardized": dept_changed,
        "missing_education_filled": missing_edu_count,
        "as_of_date": as_of_date.isoformat(),
    }
    (clean_dir / "cleaning_summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return clean_df


def main() -> None:
    root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(description="Clean HR & Education salary dataset using pandas.")
    parser.add_argument(
        "--raw-path",
        type=Path,
        default=root / "data" / "raw" / "hr_education_salaries_raw.csv",
        help="Path to raw HR salaries CSV.",
    )
    parser.add_argument(
        "--clean-dir",
        type=Path,
        default=root / "data" / "clean",
        help="Destination directory for cleaned Star-Schema CSVs.",
    )
    parser.add_argument(
        "--as-of-date",
        type=date.fromisoformat,
        default=DEFAULT_AS_OF_DATE.isoformat(),
        help="Reference cutoff date YYYY-MM-DD for future hire detection.",
    )
    args = parser.parse_args()
    out = run_pandas_cleaning(args.raw_path, args.clean_dir, args.as_of_date)
    print(f"Pandas cleaning complete: {len(out)} active records written to {args.clean_dir}")


if __name__ == "__main__":
    main()
