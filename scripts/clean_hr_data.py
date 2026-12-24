"""Clean, validate, and star-schema-shape the raw HR & Education salary dataset.

Cleaning & Business Rules:
1. Schema validation: verify all required raw CSV columns are present.
2. Text normalization: strip whitespace, standardize department casing, map blank
   education_level to 'Unspecified', uppercase employee_id.
3. Malformed record protection: rows with unparseable dates, timestamps, or numeric
   compensation values are quarantined as MALFORMED_RECORD instead of crashing.
4. Duplicate employee_id resolution:
   - Exact duplicates: retain 1 row, quarantine copies as EXACT_DUPLICATE_EMPLOYEE_ID.
   - Conflicting duplicates: retain the row with the latest record_updated_at,
     quarantine superseded rows as CONFLICTING_DUPLICATE_EMPLOYEE_ID.
5. Future hire dates & domain checks:
   - Records with hire_date > as_of_date (default 2026-12-15) are quarantined as FUTURE_HIRE_DATE.
   - Non-positive base_salary or negative bonus quarantined as INVALID_COMPENSATION.
   - Unknown department_name quarantined as UNKNOWN_DEPARTMENT.
   - Unexpected job_level or employment_type quarantined as INVALID_DOMAIN_VALUE.
6. Star-schema export:
   - Writes dim_department, dim_salary_band, dim_date, fact_employee_compensation,
     hr_salaries_clean, data_quality_quarantine, data_quality_log, and cleaning_summary.json.
"""

from __future__ import annotations

import argparse
import json
import logging
import shutil
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path

from hr_config import (
    BUSINESS_SIGNATURE_COLUMNS,
    CLEAN_EXPORT_COLUMNS,
    CANONICAL_DEPARTMENT_NAMES,
    DEFAULT_AS_OF_DATE,
    DEPARTMENT_METADATA,
    FACT_EXPORT_COLUMNS,
    QUARANTINE_EXPORT_COLUMNS,
    REQUIRED_RAW_COLUMNS,
    SALARY_BANDS,
    text_length_violations,
    VALID_EMPLOYMENT_TYPES,
    VALID_JOB_LEVELS,
    assign_salary_band,
    lookup_department_metadata,
    normalize_department,
    normalize_education,
    normalize_employee_id,
    normalize_whitespace,
)
from io_utils import load_csv_rows, write_csv_rows, write_json

logger = logging.getLogger(__name__)

# Re-export canonical constants for callers importing from clean_hr_data.
__all__ = [
    "DEFAULT_AS_OF_DATE",
    "DEPARTMENT_METADATA",
    "CANONICAL_DEPARTMENT_NAMES",
    "SALARY_BANDS",
    "CleanSummary",
    "normalize_department",
    "assign_salary_band",
    "resolve_duplicate_group",
    "compute_quarantine_payroll_impact",
    "clean_dataset",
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
    malformed_rows_quarantined: int = 0
    unknown_departments_quarantined: int = 0
    invalid_domain_rows_quarantined: int = 0
    overlength_text_rows_quarantined: int = 0


def _row_signature(row: dict[str, str]) -> tuple[str, ...]:
    """Canonical tuple of business columns to detect exact vs conflicting duplicates."""
    return tuple(row[k] for k in BUSINESS_SIGNATURE_COLUMNS)


def _parse_int_amount(raw_value: str) -> int:
    """Parse a finite whole-number amount without silently truncating decimals."""
    try:
        amount = Decimal(raw_value.strip())
    except (InvalidOperation, AttributeError) as exc:
        raise ValueError(f"invalid compensation amount {raw_value!r}") from exc
    if not amount.is_finite() or amount != amount.to_integral_value():
        raise ValueError(f"compensation amount must be a finite whole number: {raw_value!r}")
    return int(amount)


def _timestamp_sort_key(raw_value: str) -> datetime:
    """Return a UTC comparison key; treat timezone-free source timestamps as UTC."""
    normalized = raw_value.strip()
    if normalized.endswith("Z"):
        normalized = normalized[:-1] + "+00:00"
    parsed = datetime.fromisoformat(normalized)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _quarantine_entry(row: dict[str, str], issue_code: str, resolution_note: str) -> dict[str, str]:
    """Build a normalized quarantine audit record containing all expected columns."""
    entry = {col: str(row.get(col, "")) for col in QUARANTINE_EXPORT_COLUMNS}
    entry["issue_code"] = issue_code
    entry["resolution_note"] = resolution_note
    return entry


def resolve_duplicate_group(
    group: list[dict[str, str]],
) -> tuple[dict[str, str], list[dict[str, str]], int, int]:
    """Deduplicate rows sharing an employee_id, keeping the latest record_updated_at.

    Returns (winner_row, quarantined_losers, exact_dup_count, conflict_dup_count).
    """
    if len(group) == 1:
        return group[0], [], 0, 0

    group_sorted = sorted(
        group,
        key=lambda r: (
            _timestamp_sort_key(r["record_updated_at"]),
            int(r["base_salary"]),
        ),
        reverse=True,
    )
    winner = group_sorted[0]
    winner_sig = _row_signature(winner)
    emp_id = winner["employee_id"]

    losers: list[dict[str, str]] = []
    exact_count = 0
    conflict_count = 0

    for loser in group_sorted[1:]:
        is_exact = (
            _row_signature(loser) == winner_sig
            and loser["record_updated_at"] == winner["record_updated_at"]
        )
        if is_exact:
            issue_code = "EXACT_DUPLICATE_EMPLOYEE_ID"
            note = f"Exact duplicate of {emp_id}; retained first canonical row."
            exact_count += 1
        else:
            issue_code = "CONFLICTING_DUPLICATE_EMPLOYEE_ID"
            note = (
                f"Superseded by newer record_updated_at={winner['record_updated_at']} "
                f"(retained salary={winner['base_salary']}, quarantined salary={loser['base_salary']})."
            )
            conflict_count += 1
        losers.append(_quarantine_entry(loser, issue_code, note))

    return winner, losers, exact_count, conflict_count


def compute_quarantine_payroll_impact(quarantine_rows: list[dict[str, str]]) -> dict[str, int]:
    """Quantify payroll exposure across quarantined categories for executive reporting."""
    exact_dup_payroll = 0
    future_hire_payroll = 0
    stale_snapshot_payroll = 0
    stale_salary_delta = 0

    for row in quarantine_rows:
        code = row.get("issue_code", "")
        try:
            sal = _parse_int_amount(row.get("base_salary", "0"))
        except ValueError:
            sal = 0

        if code == "EXACT_DUPLICATE_EMPLOYEE_ID":
            exact_dup_payroll += sal
        elif code == "FUTURE_HIRE_DATE":
            future_hire_payroll += sal
        elif code == "CONFLICTING_DUPLICATE_EMPLOYEE_ID":
            stale_snapshot_payroll += sal
            note = row.get("resolution_note", "")
            if "retained salary=" in note:
                try:
                    retained_str = note.split("retained salary=")[1].split(",")[0]
                    stale_salary_delta += int(retained_str) - sal
                except (IndexError, ValueError):
                    pass

    return {
        "exact_dup_payroll": exact_dup_payroll,
        "stale_snapshot_payroll": stale_snapshot_payroll,
        "stale_salary_delta": stale_salary_delta,
        "future_hire_payroll": future_hire_payroll,
        "total_quarantined_rows": len(quarantine_rows),
    }


def _normalize_and_parse_row(
    raw_row: dict[str, str],
) -> tuple[dict[str, str] | None, dict[str, str] | None, bool, bool]:
    """Normalize text fields and validate parseability of date/timestamp/numeric fields.

    Returns (normalized_row, quarantine_row, dept_changed, edu_imputed).
    """
    dept_canon, dept_changed = normalize_department(raw_row["department_name"])
    edu, edu_imputed = normalize_education(raw_row["education_level"])

    emp_id = normalize_employee_id(raw_row["employee_id"])
    hire_date_str = raw_row["hire_date"].strip()
    updated_str = raw_row["record_updated_at"].strip()

    try:
        date.fromisoformat(hire_date_str)
        _timestamp_sort_key(updated_str)
        base_salary = _parse_int_amount(raw_row["base_salary"])
        bonus = _parse_int_amount(raw_row["bonus"])
    except ValueError as exc:
        q_row = _quarantine_entry(
            raw_row,
            "MALFORMED_RECORD",
            f"Unable to parse date, timestamp, or compensation field: {exc}",
        )
        return None, q_row, dept_changed, edu_imputed

    if not emp_id:
        q_row = _quarantine_entry(raw_row, "MALFORMED_RECORD", "employee_id must not be blank.")
        return None, q_row, dept_changed, edu_imputed

    normalized = {
        "employee_id": emp_id,
        "full_name": normalize_whitespace(raw_row["full_name"]),
        "department_name": dept_canon,
        "job_title": normalize_whitespace(raw_row["job_title"]),
        "job_level": normalize_whitespace(raw_row["job_level"]),
        "education_level": edu,
        "employment_type": normalize_whitespace(raw_row["employment_type"]),
        "location": normalize_whitespace(raw_row["location"]),
        "hire_date": hire_date_str,
        "base_salary": str(base_salary),
        "bonus": str(bonus),
        "record_updated_at": updated_str,
    }
    violations = text_length_violations(normalized)
    if violations:
        q_row = _quarantine_entry(
            normalized,
            "TEXT_TOO_LONG",
            "Text fields exceed database limits: " + "; ".join(violations),
        )
        return None, q_row, dept_changed, edu_imputed
    return normalized, None, dept_changed, edu_imputed


def clean_dataset(
    raw_path: Path,
    processed_dir: Path,
    as_of_date: date = DEFAULT_AS_OF_DATE,
) -> CleanSummary:
    """Run the end-to-end cleaning pipeline and emit processed star-schema files."""
    raw_rows = load_csv_rows(raw_path, required_columns=REQUIRED_RAW_COLUMNS)

    dept_standardized_count = 0
    missing_edu_count = 0
    malformed_count = 0
    overlength_count = 0
    normalized_rows: list[dict[str, str]] = []
    quarantine_rows: list[dict[str, str]] = []

    for row in raw_rows:
        norm_row, q_row, dept_changed, edu_imputed = _normalize_and_parse_row(row)
        if dept_changed:
            dept_standardized_count += 1
        if edu_imputed:
            missing_edu_count += 1
        if q_row is not None:
            if q_row["issue_code"] == "TEXT_TOO_LONG":
                overlength_count += 1
            else:
                malformed_count += 1
            quarantine_rows.append(q_row)
            continue
        assert norm_row is not None
        normalized_rows.append(norm_row)

    # Step 1: Deduplicate by employee_id
    by_emp_id: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in normalized_rows:
        by_emp_id[row["employee_id"]].append(row)

    deduped_rows: list[dict[str, str]] = []
    exact_dup_count = 0
    conflict_dup_count = 0

    for emp_id in sorted(by_emp_id):
        winner, losers, e_cnt, c_cnt = resolve_duplicate_group(by_emp_id[emp_id])
        deduped_rows.append(winner)
        quarantine_rows.extend(losers)
        exact_dup_count += e_cnt
        conflict_dup_count += c_cnt

    # Step 2: Validate hire dates, compensation, department lookup, and domain values
    clean_rows: list[dict[str, object]] = []
    future_hire_count = 0
    invalid_comp_count = 0
    unknown_dept_count = 0
    invalid_domain_count = 0

    for row in deduped_rows:
        hire_dt = date.fromisoformat(row["hire_date"])
        base_sal = int(row["base_salary"])
        bonus = int(row["bonus"])

        if hire_dt > as_of_date:
            future_hire_count += 1
            quarantine_rows.append(
                _quarantine_entry(
                    row,
                    "FUTURE_HIRE_DATE",
                    (
                        f"hire_date {hire_dt.isoformat()} exceeds as_of_date {as_of_date.isoformat()}; "
                        "excluded from active salary and historical hiring metrics."
                    ),
                )
            )
            continue

        if base_sal <= 0 or bonus < 0:
            invalid_comp_count += 1
            quarantine_rows.append(
                _quarantine_entry(row, "INVALID_COMPENSATION", "base_salary must be > 0 and bonus >= 0.")
            )
            continue

        dept_meta = lookup_department_metadata(row["department_name"])
        if dept_meta is None:
            unknown_dept_count += 1
            quarantine_rows.append(
                _quarantine_entry(
                    row,
                    "UNKNOWN_DEPARTMENT",
                    f"department_name '{row['department_name']}' is not in canonical department metadata.",
                )
            )
            continue

        if row["job_level"] not in VALID_JOB_LEVELS or row["employment_type"] not in VALID_EMPLOYMENT_TYPES:
            invalid_domain_count += 1
            quarantine_rows.append(
                _quarantine_entry(
                    row,
                    "INVALID_DOMAIN_VALUE",
                    (
                        f"Unexpected job_level='{row['job_level']}' or "
                        f"employment_type='{row['employment_type']}'."
                    ),
                )
            )
            continue

        dept_key, dept_code, dept_group = dept_meta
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
        malformed_rows_quarantined=malformed_count,
        unknown_departments_quarantined=unknown_dept_count,
        invalid_domain_rows_quarantined=invalid_domain_count,
        overlength_text_rows_quarantined=overlength_count,
    )

    write_json(processed_dir / "cleaning_summary.json", summary.__dict__)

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
    if summary.malformed_rows_quarantined:
        dq_log_rows.append({
            "issue": "MALFORMED_RECORD",
            "rule_applied": "Quarantine rows with blank employee_id or unparseable dates, timestamps, or numeric amounts.",
            "rows_affected": summary.malformed_rows_quarantined,
        })
    if summary.unknown_departments_quarantined:
        dq_log_rows.append({
            "issue": "UNKNOWN_DEPARTMENT",
            "rule_applied": "Quarantine rows whose department_name is absent from canonical department metadata.",
            "rows_affected": summary.unknown_departments_quarantined,
        })
    if summary.invalid_domain_rows_quarantined:
        dq_log_rows.append({
            "issue": "INVALID_DOMAIN_VALUE",
            "rule_applied": "Quarantine rows with unexpected job_level or employment_type values.",
            "rows_affected": summary.invalid_domain_rows_quarantined,
        })
    if summary.overlength_text_rows_quarantined:
        dq_log_rows.append({
            "issue": "TEXT_TOO_LONG",
            "rule_applied": "Quarantine rows whose normalized text fields exceed shared Oracle character limits.",
            "rows_affected": summary.overlength_text_rows_quarantined,
        })

    write_csv_rows(
        processed_dir / "data_quality_log.csv",
        dq_log_rows,
        fieldnames=["issue", "rule_applied", "rows_affected"],
    )

    logger.info(
        "Cleaned %d raw rows -> %d active, %d quarantined (as_of=%s)",
        summary.raw_row_count,
        summary.clean_row_count,
        summary.quarantined_row_count,
        summary.as_of_date,
    )
    return summary


def _write_outputs(
    processed_dir: Path,
    clean_rows: list[dict[str, object]],
    quarantine_rows: list[dict[str, str]],
) -> None:
    """Write cleaned flat table, star-schema dimensions/fact, and quarantine CSVs."""
    # 1. hr_salaries_clean.csv (always emit header even if empty)
    write_csv_rows(processed_dir / "hr_salaries_clean.csv", clean_rows, CLEAN_EXPORT_COLUMNS)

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
    write_csv_rows(
        processed_dir / "dim_department.csv",
        dim_dept_rows,
        ["department_key", "department_code", "department_name", "department_group"],
    )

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
    write_csv_rows(
        processed_dir / "dim_salary_band.csv",
        dim_band_rows,
        ["salary_band_key", "salary_band_label", "min_salary", "max_salary", "band_sort_order"],
    )

    # 4. dim_date.csv (unique hire dates present in clean dataset)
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
    write_csv_rows(
        processed_dir / "dim_date.csv",
        dim_date_rows,
        [
            "date_key",
            "full_date",
            "year_num",
            "quarter_num",
            "quarter_label",
            "month_num",
            "month_name",
            "month_short",
            "year_month",
        ],
    )

    # 5. fact_employee_compensation.csv
    fact_rows = [
        {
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
        }
        for idx, r in enumerate(clean_rows, start=1)
    ]
    write_csv_rows(processed_dir / "fact_employee_compensation.csv", fact_rows, FACT_EXPORT_COLUMNS)

    # 6. data_quality_quarantine.csv
    write_csv_rows(processed_dir / "data_quality_quarantine.csv", quarantine_rows, QUARANTINE_EXPORT_COLUMNS)


def _mirror_outputs(source_dir: Path, target_dir: Path) -> None:
    """Copy generated star-schema & DQ files from processed_dir to clean_dir without recomputing."""
    target_dir.mkdir(parents=True, exist_ok=True)
    filenames = (
        "hr_salaries_clean.csv",
        "dim_department.csv",
        "dim_salary_band.csv",
        "dim_date.csv",
        "fact_employee_compensation.csv",
        "data_quality_quarantine.csv",
        "data_quality_log.csv",
        "cleaning_summary.json",
    )
    for name in filenames:
        shutil.copy2(source_dir / name, target_dir / name)


def main() -> None:
    project_root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(description="Clean HR & Education salary dataset.")
    parser.add_argument(
        "--raw-path",
        type=Path,
        default=project_root / "data" / "raw" / "hr_education_salaries_raw.csv",
        help="Path to raw HR salaries CSV.",
    )
    parser.add_argument(
        "--processed-dir",
        type=Path,
        default=project_root / "data" / "processed",
        help="Output directory for processed Star Schema and DQ files.",
    )
    parser.add_argument(
        "--clean-dir",
        type=Path,
        default=project_root / "data" / "clean",
        help="Mirror output directory for P6/P11 compatibility.",
    )
    parser.add_argument(
        "--no-mirror",
        action="store_true",
        help="Skip mirroring outputs to --clean-dir.",
    )
    parser.add_argument(
        "--as-of-date",
        type=date.fromisoformat,
        default=DEFAULT_AS_OF_DATE.isoformat(),
        help="Reference cutoff date YYYY-MM-DD for future hire detection.",
    )
    parser.add_argument("--verbose", action="store_true", help="Enable debug/info logging.")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO if args.verbose else logging.WARNING,
        format="%(levelname)s: %(message)s",
    )

    summary = clean_dataset(args.raw_path, args.processed_dir, args.as_of_date)
    if not args.no_mirror and args.clean_dir.resolve() != args.processed_dir.resolve():
        _mirror_outputs(args.processed_dir, args.clean_dir)

    print(json.dumps(summary.__dict__, indent=2))

    q_rows = load_csv_rows(args.processed_dir / "data_quality_quarantine.csv")
    counts = Counter(row["issue_code"] for row in q_rows)
    print("Quarantine breakdown:", dict(counts))


if __name__ == "__main__":
    main()
