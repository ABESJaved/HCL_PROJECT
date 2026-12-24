"""Shared domain constants and normalization helpers for the HR analytics pipeline.

Centralizes department metadata, salary bands, valid categorical domains, and
text normalization utilities so stdlib, pandas, SQLite, verification, and UI
scripts share a single source of truth.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date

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

VALID_JOB_LEVELS: tuple[str, ...] = ("Junior", "Mid", "Senior", "Lead", "Director")
VALID_EMPLOYMENT_TYPES: tuple[str, ...] = ("Full-Time", "Part-Time", "Contract")
VALID_EDUCATION_LEVELS: tuple[str, ...] = ("Associate's", "Bachelor's", "Master's", "PhD", "Unspecified")

REQUIRED_RAW_COLUMNS: tuple[str, ...] = (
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
)

# Character limits shared with Oracle VARCHAR2 definitions and SQL*Loader fields.
RAW_TEXT_MAX_LENGTHS: dict[str, int] = {
    "employee_id": 20,
    "full_name": 120,
    "department_name": 100,
    "job_title": 120,
    "job_level": 30,
    "education_level": 40,
    "employment_type": 30,
    "location": 60,
}

BUSINESS_SIGNATURE_COLUMNS: tuple[str, ...] = (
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

CLEAN_EXPORT_COLUMNS: tuple[str, ...] = (
    "employee_id",
    "full_name",
    "department_key",
    "department_code",
    "department_name",
    "department_group",
    "job_title",
    "job_level",
    "education_level",
    "employment_type",
    "location",
    "hire_date",
    "hire_date_key",
    "hire_year_month",
    "base_salary",
    "bonus",
    "total_compensation",
    "salary_band_key",
    "salary_band_label",
    "record_updated_at",
)

FACT_EXPORT_COLUMNS: tuple[str, ...] = (
    "employee_key",
    "employee_id",
    "full_name",
    "department_key",
    "salary_band_key",
    "hire_date_key",
    "hire_date",
    "job_title",
    "job_level",
    "education_level",
    "employment_type",
    "location",
    "base_salary",
    "bonus",
    "total_compensation",
)

QUARANTINE_EXPORT_COLUMNS: tuple[str, ...] = (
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
)


def normalize_whitespace(value: str) -> str:
    """Collapse internal runs of whitespace and strip leading/trailing spaces."""
    return " ".join(value.strip().split())


def normalize_employee_id(raw_id: str) -> str:
    """Return canonical upper-cased, trimmed employee identifier."""
    return raw_id.strip().upper()


def text_length_violations(row: Mapping[str, str]) -> list[str]:
    """Describe text fields that exceed their cross-database character limits."""
    return [
        f"{column} has {len(row.get(column, ''))} characters; maximum is {limit}"
        for column, limit in RAW_TEXT_MAX_LENGTHS.items()
        if len(row.get(column, "")) > limit
    ]


def normalize_education(raw_education: str) -> tuple[str, bool]:
    """Return cleaned education level and whether a blank value was imputed."""
    cleaned = normalize_whitespace(raw_education)
    if not cleaned:
        return "Unspecified", True
    return cleaned, False


def normalize_department(raw_dept: str) -> tuple[str, bool]:
    """Return canonical department name and whether normalization modified input."""
    cleaned = normalize_whitespace(raw_dept)
    canonical = CANONICAL_DEPARTMENT_NAMES.get(cleaned.lower(), cleaned.title())
    return canonical, (canonical != raw_dept)


def lookup_department_metadata(department_name: str) -> tuple[int, str, str] | None:
    """Look up (department_key, department_code, department_group) or return None if unknown."""
    return DEPARTMENT_METADATA.get(normalize_whitespace(department_name).lower())


def assign_salary_band(base_salary: int) -> tuple[int, str]:
    """Map base salary to (salary_band_key, salary_band_label)."""
    if base_salary < 0:
        raise ValueError(f"Salary cannot be negative: {base_salary}")
    for band_key, label, min_sal, max_sal, _ in SALARY_BANDS:
        if base_salary >= min_sal and (max_sal is None or base_salary <= max_sal):
            return band_key, label
    raise ValueError(f"Unable to map salary {base_salary} to a salary band")


def format_currency(amount: int | float, decimals: int = 0) -> str:
    """Format a numeric USD compensation value consistently."""
    return f"${amount:,.{decimals}f}"
