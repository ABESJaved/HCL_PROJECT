"""Generate a reproducible synthetic HR & Education salary dataset.

Creates ``data/raw/hr_education_salaries_raw.csv`` with intentional data-quality
edge cases required for validation:
1. Duplicate employee IDs (both exact duplicates and conflicting updates)
2. Exact ties in salary within departments (to test RANK vs DENSE_RANK)
3. Future hire dates beyond the reference as-of date (2026-12-15)
4. Inconsistent department casing/whitespace and missing education levels
"""

from __future__ import annotations

import argparse
import logging
import random
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

from hr_config import DEFAULT_AS_OF_DATE, REQUIRED_RAW_COLUMNS
from io_utils import write_csv_rows

logger = logging.getLogger(__name__)

AS_OF_DATE = DEFAULT_AS_OF_DATE
SEED = 42


@dataclass(frozen=True)
class GenerationSummary:
    """Metadata describing a synthetic dataset generation run."""

    output_path: str
    seed: int
    as_of_date: str
    total_rows: int
    base_employee_count: int
    exact_duplicates_injected: int
    conflicting_duplicates_injected: int
    future_hires_injected: int

DEPARTMENTS = [
    {
        "name": "Academic Instruction",
        "titles": [
            ("Adjunct Lecturer", "Junior", (54000, 68000)),
            ("Assistant Professor", "Mid", (74000, 92000)),
            ("Associate Professor", "Senior", (94000, 115000)),
            ("Full Professor", "Lead", (118000, 145000)),
            ("Department Chair", "Director", (142000, 168000)),
        ],
    },
    {
        "name": "Educational Technology",
        "titles": [
            ("Instructional Technologist", "Junior", (58000, 72000)),
            ("LMS Administrator", "Mid", (76000, 94000)),
            ("EdTech Solutions Engineer", "Senior", (102000, 128000)),
            ("Lead Learning Architect", "Lead", (126000, 148000)),
            ("Director of EdTech", "Director", (150000, 174000)),
        ],
    },
    {
        "name": "Institutional Research",
        "titles": [
            ("Junior Data Analyst", "Junior", (56000, 70000)),
            ("Institutional Research Analyst", "Mid", (74000, 92000)),
            ("Senior BI Engineer", "Senior", (96000, 118000)),
            ("Principal Analytics Lead", "Lead", (120000, 140000)),
            ("Director of Analytics", "Director", (142000, 162000)),
        ],
    },
    {
        "name": "Student Services",
        "titles": [
            ("Academic Advisor I", "Junior", (46000, 58000)),
            ("Financial Aid Specialist", "Mid", (58000, 72000)),
            ("Senior Career Counselor", "Senior", (72000, 88000)),
            ("Associate Dean of Students", "Lead", (92000, 112000)),
            ("Dean of Student Services", "Director", (116000, 138000)),
        ],
    },
    {
        "name": "Finance & Grants",
        "titles": [
            ("Grants Coordinator", "Junior", (52000, 65000)),
            ("Budget Analyst", "Mid", (68000, 84000)),
            ("Senior Sponsored Programs Manager", "Senior", (88000, 108000)),
            ("Controller", "Lead", (114000, 134000)),
            ("VP of Finance & Grants", "Director", (140000, 165000)),
        ],
    },
    {
        "name": "Human Resources",
        "titles": [
            ("HR Coordinator", "Junior", (48000, 60000)),
            ("Talent Acquisition Specialist", "Mid", (64000, 78000)),
            ("HR Business Partner", "Senior", (80000, 98000)),
            ("Compensation & Benefits Lead", "Lead", (100000, 120000)),
            ("Chief Human Resources Officer", "Director", (128000, 152000)),
        ],
    },
]

FIRST_NAMES = [
    "Aarav", "Elena", "Marcus", "Priya", "Sophia", "Daniel", "Nadia", "Liam",
    "Hannah", "Mateo", "Chloe", "Omar", "Grace", "Noah", "Ananya", "Lucas",
    "Maya", "Ethan", "Zara", "Caleb", "Rohan", "Claire", "Isaac", "Nora",
    "Vikram", "Julia", "Samuel", "Leila", "Benjamin", "Aisha", "Owen", "Fatima",
]

LAST_NAMES = [
    "Patel", "Ramirez", "Chen", "Johnson", "Kim", "O'Connor", "Hassan", "Brooks",
    "Nair", "Silva", "Williams", "Alvarez", "Thompson", "Singh", "Martinez",
    "Bennett", "Kulkarni", "Foster", "Nguyen", "Reed", "Desai", "Morgan",
    "Carter", "Rao", "Price", "Cooper", "Howard", "Ward", "Torres", "Murphy",
]

EDUCATION_LEVELS = ["Bachelor's", "Master's", "PhD", "Associate's"]
EMPLOYMENT_TYPES = ["Full-Time", "Full-Time", "Full-Time", "Full-Time", "Part-Time", "Contract"]
LOCATIONS = ["Main Campus", "North Campus", "Remote", "Downtown Center"]


def _random_hire_date(rng: random.Random, start: date, end: date) -> date:
    span = (end - start).days
    return start + timedelta(days=rng.randint(0, span))


def build_raw_dataset(
    output_path: Path,
    seed: int = SEED,
    as_of_date: date = AS_OF_DATE,
) -> int:
    """Build and write the raw HR & Education salary CSV file."""
    return generate_dataset_with_summary(output_path, seed=seed, as_of_date=as_of_date).total_rows


def generate_dataset_with_summary(
    output_path: Path,
    seed: int = SEED,
    as_of_date: date = AS_OF_DATE,
) -> GenerationSummary:
    """Build and write the raw HR CSV and return a structured generation summary."""
    start_date = date(2024, 1, 5)
    if as_of_date < start_date:
        raise ValueError(f"as_of_date ({as_of_date}) must be on or after {start_date}")

    rng = random.Random(seed)
    rows: list[dict[str, str]] = []

    emp_num = 1001
    # 200 valid base employees distributed across 6 departments (~33-34 per dept)
    dept_counts = [36, 34, 32, 36, 32, 30]
    base_employee_count = sum(dept_counts)

    for dept, count in zip(DEPARTMENTS, dept_counts):
        for i in range(count):
            emp_id = f"EMP-{emp_num}"
            emp_num += 1
            full_name = f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)}"
            # Weight job levels realistically (more Junior/Mid/Senior, fewer Lead/Director)
            level_idx = rng.choices([0, 1, 2, 3, 4], weights=[25, 32, 25, 12, 6])[0]
            job_title, job_level, (sal_min, sal_max) = dept["titles"][level_idx]
            # Round salary to nearest $500 so organic + intentional ties appear cleanly
            base_salary = rng.randrange(sal_min, sal_max + 1, 500)
            bonus = rng.randrange(1000, 12000, 500) if job_level in ("Senior", "Lead", "Director") else rng.randrange(0, 4500, 500)
            hire_dt = _random_hire_date(rng, start_date, as_of_date)

            edu = rng.choice(EDUCATION_LEVELS)
            if dept["name"] == "Academic Instruction" and job_level in ("Senior", "Lead", "Director"):
                edu = rng.choice(["PhD", "PhD", "Master's"])

            emp_type = rng.choice(EMPLOYMENT_TYPES)
            location = rng.choice(LOCATIONS)

            # Inject messy casing/whitespace on ~10% of rows
            dept_raw = dept["name"]
            if i % 11 == 0:
                dept_raw = f"  {dept_raw.lower()} "
            elif i % 13 == 0:
                dept_raw = dept_raw.upper()

            # Inject a few blank education levels
            if emp_num % 47 == 0:
                edu = ""

            rows.append({
                "employee_id": emp_id,
                "full_name": full_name,
                "department_name": dept_raw,
                "job_title": job_title,
                "job_level": job_level,
                "education_level": edu,
                "employment_type": emp_type,
                "location": location,
                "hire_date": hire_dt.isoformat(),
                "base_salary": str(base_salary),
                "bonus": str(bonus),
                "record_updated_at": f"{hire_dt.isoformat()}T09:00:00",
            })

    # Inject explicit salary ties inside specific departments so RANK vs DENSE_RANK diverges clearly
    tie_overrides = [
        # Academic Instruction: two tied at 152000 (top ranks), three tied at 115000
        ("EMP-1002", "Academic Instruction", "Department Chair", "Director", 152000),
        ("EMP-1003", "Academic Instruction", "Department Chair", "Director", 152000),
        ("EMP-1006", "Academic Instruction", "Associate Professor", "Senior", 115000),
        ("EMP-1007", "Academic Instruction", "Associate Professor", "Senior", 115000),
        ("EMP-1008", "Academic Instruction", "Associate Professor", "Senior", 115000),
        # Educational Technology: two tied at 128000, two tied at 104000
        ("EMP-1040", "Educational Technology", "EdTech Solutions Engineer", "Senior", 128000),
        ("EMP-1041", "Educational Technology", "Lead Learning Architect", "Lead", 128000),
        ("EMP-1042", "Educational Technology", "EdTech Solutions Engineer", "Senior", 104000),
        ("EMP-1043", "Educational Technology", "EdTech Solutions Engineer", "Senior", 104000),
        # Institutional Research: two tied at 98500
        ("EMP-1075", "Institutional Research", "Senior BI Engineer", "Senior", 98500),
        ("EMP-1076", "Institutional Research", "Senior BI Engineer", "Senior", 98500),
        # Human Resources: two tied at 82000
        ("EMP-1175", "Human Resources", "HR Business Partner", "Senior", 82000),
        ("EMP-1176", "Human Resources", "HR Business Partner", "Senior", 82000),
    ]
    row_by_id = {r["employee_id"]: r for r in rows}
    for emp_id, dept_name, title, level, salary in tie_overrides:
        target = row_by_id[emp_id]
        target["department_name"] = dept_name
        target["job_title"] = title
        target["job_level"] = level
        target["base_salary"] = str(salary)

    # Edge Case 1a: Exact duplicate employee IDs (5 exact copies)
    exact_dup_ids = ["EMP-1005", "EMP-1022", "EMP-1051", "EMP-1088", "EMP-1130"]
    for eid in exact_dup_ids:
        rows.append(dict(row_by_id[eid]))

    # Edge Case 1b: Conflicting duplicate employee IDs (5 stale older records with lower salary)
    conflict_dup_ids = ["EMP-1012", "EMP-1038", "EMP-1072", "EMP-1110", "EMP-1172"]
    for eid in conflict_dup_ids:
        current = row_by_id[eid]
        # Ensure current has a clearly newer update timestamp
        current["record_updated_at"] = "2026-11-01T14:30:00"
        stale = dict(current)
        stale["base_salary"] = str(int(current["base_salary"]) - 6000)
        stale["record_updated_at"] = "2025-06-15T08:00:00"
        rows.append(stale)

    # Keep injected future hires beyond the selected cutoff for every supported run.
    future_hires = [
        ("EMP-1201", "Jordan Ellis", "Academic Instruction", "Assistant Professor", "Mid", "PhD", "Full-Time", "Main Campus", (as_of_date + timedelta(days=26)).isoformat(), "86000", "2000"),
        ("EMP-1202", "Sienna Park", "Educational Technology", "EdTech Solutions Engineer", "Senior", "Master's", "Full-Time", "Remote", (as_of_date + timedelta(days=48)).isoformat(), "118000", "5000"),
        ("EMP-1203", "Devon Brooks", "Institutional Research", "Senior BI Engineer", "Senior", "Master's", "Full-Time", "Main Campus", (as_of_date + timedelta(days=90)).isoformat(), "105000", "4000"),
        ("EMP-1204", "Meera Kapoor", "Student Services", "Academic Advisor I", "Junior", "Bachelor's", "Full-Time", "North Campus", (as_of_date + timedelta(days=111)).isoformat(), "54000", "1000"),
        ("EMP-1205", "Tariq Mansour", "Finance & Grants", "Budget Analyst", "Mid", "Master's", "Full-Time", "Downtown Center", (as_of_date + timedelta(days=148)).isoformat(), "79000", "2500"),
        ("EMP-1206", "Clara Lindqvist", "Human Resources", "HR Business Partner", "Senior", "Master's", "Full-Time", "Main Campus", (as_of_date + timedelta(days=187)).isoformat(), "91000", "3000"),
    ]
    for emp_id, name, dept, title, level, edu, etype, loc, hdate, sal, bon in future_hires:
        rows.append({
            "employee_id": emp_id,
            "full_name": name,
            "department_name": dept,
            "job_title": title,
            "job_level": level,
            "education_level": edu,
            "employment_type": etype,
            "location": loc,
            "hire_date": hdate,
            "base_salary": sal,
            "bonus": bon,
            "record_updated_at": "2026-12-10T10:00:00",
        })

    # Shuffle deterministically so duplicates and future hires are interleaved realistically
    rng.shuffle(rows)

    total_written = write_csv_rows(output_path, rows, REQUIRED_RAW_COLUMNS)
    logger.info("Generated %d raw HR records at %s (seed=%d)", total_written, output_path, seed)
    return GenerationSummary(
        output_path=str(output_path),
        seed=seed,
        as_of_date=as_of_date.isoformat(),
        total_rows=total_written,
        base_employee_count=base_employee_count,
        exact_duplicates_injected=len(exact_dup_ids),
        conflicting_duplicates_injected=len(conflict_dup_ids),
        future_hires_injected=len(future_hires),
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate reproducible synthetic HR & Education salary dataset.")
    project_root = Path(__file__).resolve().parent.parent
    parser.add_argument(
        "--output",
        type=Path,
        default=project_root / "data" / "raw" / "hr_education_salaries_raw.csv",
        help="Destination path for the generated raw CSV.",
    )
    parser.add_argument("--seed", type=int, default=SEED, help="Random seed for deterministic output.")
    parser.add_argument(
        "--as-of-date",
        type=date.fromisoformat,
        default=AS_OF_DATE.isoformat(),
        help="Reference cutoff date YYYY-MM-DD for historical hires.",
    )
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    summary = generate_dataset_with_summary(
        output_path=args.output,
        seed=args.seed,
        as_of_date=args.as_of_date,
    )
    print(f"Generated {summary.total_rows} raw HR records at {summary.output_path} (seed={summary.seed})")


if __name__ == "__main__":
    main()
