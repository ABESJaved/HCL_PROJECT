"""Clean, validate, and star-schema-shape the raw HR & Education salary dataset.

Cleaning & Business Rules:
1. Text normalization: strip whitespace, standardize department casing, map blank
   education_level to 'Unspecified'.
2. Duplicate employee_id resolution:
   - Exact duplicates: retain 1 row, quarantine copies as EXACT_DUPLICATE_EMPLOYEE_ID.
   - Conflicting duplicates: retain the row with the latest record_updated_at,
     quarantine superseded rows as CONFLICTING_DUPLICATE_EMPLOYEE_ID.
3. Future hire dates:
   - Records with hire_date > as_of_date (default 2026-12-15) are excluded from active
     analytics and quarantined as FUTURE_HIRE_DATE.
4. Invalid compensation:
   - Non-positive base_salary or negative bonus quarantined as INVALID_COMPENSATION.
5. Star-schema export:
   - Writes dim_department, dim_salary_band, dim_date, fact_employee_compensation,
     hr_salaries_clean, data_quality_quarantine, and cleaning_summary.json.
"""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

DEFAULT_AS_OF_DATE = date(2026, 12, 15)

DEPARTMENT_METADATA: dict[str, tuple[int, str, str]] = {
    "academic instruction": (1, "DEPT-101", "Academic"),
    "educational technology": (2, "DEPT-102", "Technology"),
    "institutional research": (3, "DEPT-103", "Analytics"),
    "student services": (4, "DEPT-104", "Operations"),
    "finance & grants": (5, "DEPT-105", "Administration"),
    "human resources": (6, "DEPT-106", "Administration"),
}

CANONICAL_DEPARTMENT_NAMES: dict[str, str] = {
    "academic instruction": "Academic Instruction",
    "educational technology": "Educational Technology",
    "institutional research": "Institutional Research",
    "student services": "Student Services",
    "finance & grants": "Finance & Grants",
    "human resources": "Human Resources",
}

SALARY_BANDS: list[tuple[int, str, int, int | None, int]] = [
    (1, "Band 1: < $60k", 0, 59999, 1),
    (2, "Band 2: $60k - $84.9k", 60000, 84999, 2),
    (3, "Band 3: $85k - $109.9k", 85000, 109999, 3),
    (4, "Band 4: $110k - $134.9k", 110000, 134999, 4),
    (5, "Band 5: >= $135k", 135000, None, 5),
]


@dataclass(frozen=True)
class CleanSummary:
    raw_row_count: int
    clean_row_count: int
    quarantined_row_count: int
    exact_duplicates_removed: int
    conflicting_duplicates_superseded: int
    future_hires_quarantined: int
    invalid_compensation_quarantined: int
    department_casing_standardized: int
    missing_education_filled: int
    as_of_date: str


def normalize_department(raw_dept: str) -> tuple[str, bool]:
    """Return canonical department name and whether normalization modified input."""
    cleaned = " ".join(raw_dept.strip().split())
    canonical = CANONICAL_DEPARTMENT_NAMES.get(cleaned.lower(), cleaned.title())
    return canonical, (canonical != raw_dept)


def assign_salary_band(base_salary: int) -> tuple[int, str]:
    """Map base salary to (salary_band_key, salary_band_label)."""
    for band_key, label, min_sal, max_sal, _ in SALARY_BANDS:
        if base_salary >= min_sal and (max_sal is None or base_salary <= max_sal):
            return band_key, label
    raise ValueError(f"Unable to map salary {base_salary} to a salary band")


def _row_signature(row: dict[str, str]) -> tuple[str, ...]:
    """Canonical tuple of business columns to detect exact vs conflicting duplicates."""
    keys = (
        "employee_id",
        "full_name",
        "department_name",
        "job_title",
        "job_level",
        "education_level",
        "employment_type",
        "location",
        "hire_date",
        "base_salary",
        "bonus",
    )
    return tuple(row[k] for k in keys)


def clean_dataset(
    raw_path: Path,
    processed_dir: Path,
    as_of_date: date = DEFAULT_AS_OF_DATE,
) -> CleanSummary:
    """Run the end-to-end cleaning pipeline and emit processed star-schema files."""
    with raw_path.open("r", newline="", encoding="utf-8") as fh:
        raw_rows = list(csv.DictReader(fh))

    dept_standardized_count = 0
    missing_edu_count = 0
    normalized_rows: list[dict[str, str]] = []

    for row in raw_rows:
        dept_canon, dept_changed = normalize_department(row["department_name"])
        if dept_changed:
            dept_standardized_count += 1

        edu = row["education_level"].strip()
        if not edu:
            edu = "Unspecified"
            missing_edu_count += 1

        normalized_rows.append({
            "employee_id": row["employee_id"].strip().upper(),
            "full_name": " ".join(row["full_name"].strip().split()),
            "department_name": dept_canon,
            "job_title": " ".join(row["job_title"].strip().split()),
            "job_level": row["job_level"].strip(),
            "education_level": edu,
            "employment_type": row["employment_type"].strip(),
            "location": row["location"].strip(),
            "hire_date": row["hire_date"].strip(),
            "base_salary": str(int(float(row["base_salary"].strip()))),
            "bonus": str(int(float(row["bonus"].strip()))),
            "record_updated_at": row["record_updated_at"].strip(),
        })

    # Step 1: Deduplicate by employee_id
    by_emp_id: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in normalized_rows:
        by_emp_id[row["employee_id"]].append(row)

    deduped_rows: list[dict[str, str]] = []
    quarantine_rows: list[dict[str, str]] = []
    exact_dup_count = 0
    conflict_dup_count = 0

    for emp_id in sorted(by_emp_id):
        group = by_emp_id[emp_id]
        if len(group) == 1:
            deduped_rows.append(group[0])
            continue

        # Sort newest update first; tie-break deterministically by base_salary desc
        group_sorted = sorted(
            group,
            key=lambda r: (
                datetime.fromisoformat(r["record_updated_at"]),
                int(r["base_salary"]),
            ),
            reverse=True,
        )
        winner = group_sorted[0]
        winner_sig = _row_signature(winner)
        deduped_rows.append(winner)

        for loser in group_sorted[1:]:
            is_exact = _row_signature(loser) == winner_sig and loser["record_updated_at"] == winner["record_updated_at"]
            if is_exact:
                issue_code = "EXACT_DUPLICATE_EMPLOYEE_ID"
                note = f"Exact duplicate of {emp_id}; retained first canonical row."
                exact_dup_count += 1
            else:
                issue_code = "CONFLICTING_DUPLICATE_EMPLOYEE_ID"
                note = (
                    f"Superseded by newer record_updated_at={winner['record_updated_at']} "
                    f"(retained salary={winner['base_salary']}, quarantined salary={loser['base_salary']})."
                )
                conflict_dup_count += 1

            q_row = dict(loser)
            q_row["issue_code"] = issue_code
            q_row["resolution_note"] = note
            quarantine_rows.append(q_row)

    # Step 2: Validate hire dates and compensation amounts
    clean_rows: list[dict[str, object]] = []
    future_hire_count = 0
    invalid_comp_count = 0

    for row in deduped_rows:
        hire_dt = date.fromisoformat(row["hire_date"])
        base_sal = int(row["base_salary"])
        bonus = int(row["bonus"])

        if hire_dt > as_of_date:
            future_hire_count += 1
            q_row = dict(row)
            q_row["issue_code"] = "FUTURE_HIRE_DATE"
            q_row["resolution_note"] = (
                f"hire_date {hire_dt.isoformat()} exceeds as_of_date {as_of_date.isoformat()}; "
                "excluded from active salary and historical hiring metrics."
            )
            quarantine_rows.append(q_row)
            continue

        if base_sal <= 0 or bonus < 0:
            invalid_comp_count += 1
            q_row = dict(row)
            q_row["issue_code"] = "INVALID_COMPENSATION"
            q_row["resolution_note"] = "base_salary must be > 0 and bonus >= 0."
            quarantine_rows.append(q_row)
            continue

        dept_key, dept_code, dept_group = DEPARTMENT_METADATA[row["department_name"].lower()]
        band_key, band_label = assign_salary_band(base_sal)

        clean_rows.append({
            "employee_id": row["employee_id"],
            "full_name": row["full_name"],
            "department_key": dept_key,
            "department_code": dept_code,
            "department_name": row["department_name"],
            "department_group": dept_group,
            "job_title": row["job_title"],
            "job_level": row["job_level"],
            "education_level": row["education_level"],
            "employment_type": row["employment_type"],
            "location": row["location"],
            "hire_date": hire_dt.isoformat(),
            "hire_date_key": int(hire_dt.strftime("%Y%m%d")),
            "hire_year_month": hire_dt.strftime("%Y-%m"),
            "base_salary": base_sal,
            "bonus": bonus,
            "total_compensation": base_sal + bonus,
            "salary_band_key": band_key,
            "salary_band_label": band_label,
            "record_updated_at": row["record_updated_at"],
        })

    # Sort clean rows deterministically by department_key, base_salary desc, employee_id
    clean_rows.sort(key=lambda r: (int(r["department_key"]), -int(r["base_salary"]), str(r["employee_id"])))

    processed_dir.mkdir(parents=True, exist_ok=True)
    _write_outputs(processed_dir, clean_rows, quarantine_rows)

    summary = CleanSummary(
        raw_row_count=len(raw_rows),
        clean_row_count=len(clean_rows),
        quarantined_row_count=len(quarantine_rows),
        exact_duplicates_removed=exact_dup_count,
        conflicting_duplicates_superseded=conflict_dup_count,
        future_hires_quarantined=future_hire_count,
        invalid_compensation_quarantined=invalid_comp_count,
        department_casing_standardized=dept_standardized_count,
        missing_education_filled=missing_edu_count,
        as_of_date=as_of_date.isoformat(),
    )

    with (processed_dir / "cleaning_summary.json").open("w", encoding="utf-8") as fh:
        json.dump(summary.__dict__, fh, indent=2)

    dq_log_rows = [
        {
            "issue": "DEPARTMENT_CASING_WHITESPACE",
            "rule_applied": "Trim whitespace and map department_name to canonical Title Case.",
            "rows_affected": summary.department_casing_standardized,
        },
        {
            "issue": "MISSING_EDUCATION_LEVEL",
            "rule_applied": "Impute blank education_level values with 'Unspecified'.",
            "rows_affected": summary.missing_education_filled,
        },
        {
            "issue": "EXACT_DUPLICATE_EMPLOYEE_ID",
            "rule_applied": "Retain one canonical record per exact duplicate employee_id and quarantine extras.",
            "rows_affected": summary.exact_duplicates_removed,
        },
        {
            "issue": "CONFLICTING_DUPLICATE_EMPLOYEE_ID",
            "rule_applied": "Keep row with latest record_updated_at (tie-break base_salary DESC) and quarantine stale rows.",
            "rows_affected": summary.conflicting_duplicates_superseded,
        },
        {
            "issue": "FUTURE_HIRE_DATE",
            "rule_applied": f"Quarantine rows with hire_date > {summary.as_of_date} from active payroll and historical trends.",
            "rows_affected": summary.future_hires_quarantined,
        },
        {
            "issue": "INVALID_COMPENSATION",
            "rule_applied": "Quarantine rows where base_salary <= 0 or bonus < 0.",
            "rows_affected": summary.invalid_compensation_quarantined,
        },
    ]
    with (processed_dir / "data_quality_log.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=["issue", "rule_applied", "rows_affected"])
        writer.writeheader()
        writer.writerows(dq_log_rows)

    return summary


def _write_outputs(
    processed_dir: Path,
    clean_rows: list[dict[str, object]],
    quarantine_rows: list[dict[str, str]],
) -> None:
    """Write cleaned flat table, star-schema dimensions/fact, and quarantine CSVs."""
    # 1. hr_salaries_clean.csv
    if clean_rows:
        clean_fields = list(clean_rows[0].keys())
        with (processed_dir / "hr_salaries_clean.csv").open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=clean_fields)
            writer.writeheader()
            writer.writerows(clean_rows)

    # 2. dim_department.csv
    dim_dept_rows = [
        {
            "department_key": meta[0],
            "department_code": meta[1],
            "department_name": CANONICAL_DEPARTMENT_NAMES[key],
            "department_group": meta[2],
        }
        for key, meta in sorted(DEPARTMENT_METADATA.items(), key=lambda item: item[1][0])
    ]
    with (processed_dir / "dim_department.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=["department_key", "department_code", "department_name", "department_group"])
        writer.writeheader()
        writer.writerows(dim_dept_rows)

    # 3. dim_salary_band.csv
    dim_band_rows = [
        {
            "salary_band_key": band_key,
            "salary_band_label": label,
            "min_salary": min_sal,
            "max_salary": "" if max_sal is None else max_sal,
            "band_sort_order": sort_order,
        }
        for band_key, label, min_sal, max_sal, sort_order in SALARY_BANDS
    ]
    with (processed_dir / "dim_salary_band.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=["salary_band_key", "salary_band_label", "min_salary", "max_salary", "band_sort_order"])
        writer.writeheader()
        writer.writerows(dim_band_rows)

    # 4. dim_date.csv (unique hire dates present in clean dataset, plus continuous month coverage 2024-01..2026-12)
    unique_dates = sorted({date.fromisoformat(str(r["hire_date"])) for r in clean_rows})
    dim_date_rows = []
    for dt in unique_dates:
        quarter = (dt.month - 1) // 3 + 1
        dim_date_rows.append({
            "date_key": int(dt.strftime("%Y%m%d")),
            "full_date": dt.isoformat(),
            "year_num": dt.year,
            "quarter_num": quarter,
            "quarter_label": f"{dt.year}-Q{quarter}",
            "month_num": dt.month,
            "month_name": dt.strftime("%B"),
            "month_short": dt.strftime("%b"),
            "year_month": dt.strftime("%Y-%m"),
        })
    with (processed_dir / "dim_date.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(
            fh,
            fieldnames=["date_key", "full_date", "year_num", "quarter_num", "quarter_label", "month_num", "month_name", "month_short", "year_month"],
        )
        writer.writeheader()
        writer.writerows(dim_date_rows)

    # 5. fact_employee_compensation.csv
    fact_rows = []
    for idx, r in enumerate(clean_rows, start=1):
        fact_rows.append({
            "employee_key": idx,
            "employee_id": r["employee_id"],
            "full_name": r["full_name"],
            "department_key": r["department_key"],
            "salary_band_key": r["salary_band_key"],
            "hire_date_key": r["hire_date_key"],
            "hire_date": r["hire_date"],
            "job_title": r["job_title"],
            "job_level": r["job_level"],
            "education_level": r["education_level"],
            "employment_type": r["employment_type"],
            "location": r["location"],
            "base_salary": r["base_salary"],
            "bonus": r["bonus"],
            "total_compensation": r["total_compensation"],
        })
    if fact_rows:
        with (processed_dir / "fact_employee_compensation.csv").open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=list(fact_rows[0].keys()))
            writer.writeheader()
            writer.writerows(fact_rows)

    # 6. data_quality_quarantine.csv
    q_fields = [
        "employee_id",
        "full_name",
        "department_name",
        "job_title",
        "job_level",
        "education_level",
        "employment_type",
        "location",
        "hire_date",
        "base_salary",
        "bonus",
        "record_updated_at",
        "issue_code",
        "resolution_note",
    ]
    with (processed_dir / "data_quality_quarantine.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=q_fields)
        writer.writeheader()
        writer.writerows(quarantine_rows)


def main() -> None:
    parser = argparse.ArgumentParser(description="Clean HR & Education salary dataset.")
    parser.add_argument(
        "--as-of-date",
        default=DEFAULT_AS_OF_DATE.isoformat(),
        help="Reference cutoff date YYYY-MM-DD for future hire detection.",
    )
    args = parser.parse_args()

    project_root = Path(__file__).resolve().parent.parent
    raw_file = project_root / "data" / "raw" / "hr_education_salaries_raw.csv"
    processed_dir = project_root / "data" / "processed"
    clean_dir = project_root / "data" / "clean"

    as_of = date.fromisoformat(args.as_of_date)
    summary = clean_dataset(raw_file, processed_dir, as_of)
    # Mirror clean outputs to data/clean/ for P6/P11 compatibility
    clean_dataset(raw_file, clean_dir, as_of)
    print(json.dumps(summary.__dict__, indent=2))

    # Print quarantine breakdown
    with (processed_dir / "data_quality_quarantine.csv").open("r", newline="", encoding="utf-8") as fh:
        counts = Counter(row["issue_code"] for row in csv.DictReader(fh))
    print("Quarantine breakdown:", dict(counts))


if __name__ == "__main__":
    main()
