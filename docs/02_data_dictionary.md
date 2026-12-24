# Data Dictionary (Excel-Ready)

> **Tip for Excel:** A CSV copy is also saved at [`docs/data_dictionary.csv`](data_dictionary.csv) so you can open it directly in Microsoft Excel without manual formatting.

## Raw Dataset Summary (P4)
- **File:** `data/raw/hr_education_salaries_raw.csv` (`216` rows, `12` columns, generated with `SEED = 42`)
- **Injected Data-Quality Edge Cases:**
  1. `5` exact duplicate `employee_id` rows (`EMP-1005`, `EMP-1022`, `EMP-1051`, `EMP-1088`, `EMP-1130`)
  2. `5` conflicting duplicate `employee_id` rows with stale `2025-06-15` snapshots and `-$6,000` lower salary (`EMP-1012`, `EMP-1038`, `EMP-1072`, `EMP-1110`, `EMP-1172`)
  3. `6` future hire dates in `2027-01`..`2027-06` (`EMP-1201`..`EMP-1206`, beyond `2026-12-15`)
  4. `34` inconsistent department name casing/whitespace strings (e.g., `"  human resources "`, `"ACADEMIC INSTRUCTION"`)
  5. `4` missing/blank `education_level` values
  6. `27` within-department salary tie groups (intentional ties at `$152,000`, `$115,000`, `$128,000`, `$104,000`, `$98,500`, `$82,000`, etc.)

---

## Complete Column Data Dictionary

| Table | Column | Type | Description | Example / Rule |
|---|---|---|---|---|
| `hr_education_salaries_raw` | `employee_id` | `VARCHAR(20)` | Source employee identifier | `EMP-1001` (must be unique after dedup) |
| `hr_education_salaries_raw` | `full_name` | `VARCHAR(120)` | Employee full name | `Elena Ramirez` (whitespace trimmed) |
| `hr_education_salaries_raw` | `department_name` | `VARCHAR(100)` | Raw department label | `"  human resources "` -> normalized to `Human Resources` |
| `hr_education_salaries_raw` | `job_title` | `VARCHAR(120)` | Employee role title | `Associate Professor` |
| `hr_education_salaries_raw` | `job_level` | `VARCHAR(30)` | Career seniority tier | `Junior`, `Mid`, `Senior`, `Lead`, `Director` |
| `hr_education_salaries_raw` | `education_level` | `VARCHAR(40)` | Highest academic credential | `PhD`, `Master's`, `Bachelor's`, `Associate's`, or `Unspecified` |
| `hr_education_salaries_raw` | `employment_type` | `VARCHAR(30)` | Work arrangement category | `Full-Time`, `Part-Time`, `Contract` |
| `hr_education_salaries_raw` | `location` | `VARCHAR(60)` | Campus or work location | `Main Campus`, `North Campus`, `Remote`, `Downtown Center` |
| `hr_education_salaries_raw` | `hire_date` | `DATE` | Employee start date (`YYYY-MM-DD`) | `2025-04-14` (quarantined if `> 2026-12-15`) |
| `hr_education_salaries_raw` | `base_salary` | `INTEGER` | Annual base salary in USD | `115000` (must be `> 0`) |
| `hr_education_salaries_raw` | `bonus` | `INTEGER` | Annual bonus in USD | `4500` (must be `>= 0`) |
| `hr_education_salaries_raw` | `record_updated_at` | `TIMESTAMP` | Source record modification timestamp | `2026-11-01T14:30:00` (latest wins duplicate tie-break) |
| `dim_department` | `department_key` | `INTEGER (PK)` | Surrogate primary key | `1`..`6` |
| `dim_department` | `department_code` | `VARCHAR(20)` | Unique canonical department code | `DEPT-101` |
| `dim_department` | `department_name` | `VARCHAR(100)` | Standardized department name | `Academic Instruction` |
| `dim_department` | `department_group` | `VARCHAR(50)` | Functional rollup group | `Academic`, `Technology`, `Analytics`, `Operations`, `Administration` |
| `dim_salary_band` | `salary_band_key` | `INTEGER (PK)` | Surrogate primary key | `1`..`5` |
| `dim_salary_band` | `salary_band_label` | `VARCHAR(50)` | Display label for BI visuals | `Band 3: $85k - $109.9k` |
| `dim_salary_band` | `min_salary` | `INTEGER` | Inclusive lower bound (USD) | `85000` |
| `dim_salary_band` | `max_salary` | `INTEGER` | Inclusive upper bound (NULL = unbounded) | `109999` (`>= min_salary`) |
| `dim_salary_band` | `band_sort_order` | `INTEGER` | Explicit Power BI sort column | `1`..`5` |
| `dim_date` | `date_key` | `INTEGER (PK)` | Smart date key (`YYYYMMDD`) | `20250414` |
| `dim_date` | `full_date` | `DATE` | Calendar date (`YYYY-MM-DD`) | `2025-04-14` |
| `dim_date` | `year_num` | `INTEGER` | Calendar year | `2025` |
| `dim_date` | `quarter_num` | `INTEGER` | Quarter number (`1`–`4`) | `2` |
| `dim_date` | `quarter_label` | `VARCHAR(10)` | Year-Quarter display label | `2025-Q2` |
| `dim_date` | `month_num` | `INTEGER` | Month number (`1`–`12`) | `4` |
| `dim_date` | `month_name` | `VARCHAR(15)` | Full English month name | `April` |
| `dim_date` | `month_short` | `VARCHAR(3)` | Abbreviated month name | `Apr` |
| `dim_date` | `year_month` | `CHAR(7)` | Sortable `YYYY-MM` period | `2025-04` |
| `fact_employee_compensation` | `employee_key` | `INTEGER (PK)` | Surrogate fact key | `1`..`200` |
| `fact_employee_compensation` | `employee_id` | `VARCHAR(20)` | Unique business employee key | `EMP-1002` |
| `fact_employee_compensation` | `full_name` | `VARCHAR(120)` | Standardized employee name | `Marcus Chen` |
| `fact_employee_compensation` | `department_key` | `INTEGER (FK)` | References `dim_department(department_key)` | `1` |
| `fact_employee_compensation` | `salary_band_key` | `INTEGER (FK)` | References `dim_salary_band(salary_band_key)` | `4` |
| `fact_employee_compensation` | `hire_date_key` | `INTEGER (FK)` | References `dim_date(date_key)` | `20240819` |
| `fact_employee_compensation` | `hire_date` | `DATE` | Validated hire date (`<= 2026-12-15`) | `2024-08-19` |
| `fact_employee_compensation` | `job_title` | `VARCHAR(120)` | Role title | `Senior BI Engineer` |
| `fact_employee_compensation` | `job_level` | `VARCHAR(30)` | Seniority level | `Senior` |
| `fact_employee_compensation` | `education_level` | `VARCHAR(40)` | Cleaned education credential | `Master's` (blanks -> `Unspecified`) |
| `fact_employee_compensation` | `employment_type` | `VARCHAR(30)` | Contract/employment category | `Full-Time` |
| `fact_employee_compensation` | `location` | `VARCHAR(60)` | Work campus/location | `Main Campus` |
| `fact_employee_compensation` | `base_salary` | `INTEGER` | Validated annual base salary (`> 0`) | `115000` |
| `fact_employee_compensation` | `bonus` | `INTEGER` | Validated annual bonus (`>= 0`) | `5500` |
| `fact_employee_compensation` | `total_compensation` | `INTEGER` | Derived `base_salary + bonus` | `120500` |
| `data_quality_quarantine` | `employee_id` | `VARCHAR(20)` | Quarantined employee identifier | `EMP-1201` |
| `data_quality_quarantine` | `full_name` | `VARCHAR(120)` | Employee full name from raw/normalized record | `Jordan Ellis` |
| `data_quality_quarantine` | `department_name` | `VARCHAR(100)` | Standardized department name | `Academic Instruction` |
| `data_quality_quarantine` | `job_title` | `VARCHAR(120)` | Role title | `Assistant Professor` |
| `data_quality_quarantine` | `job_level` | `VARCHAR(30)` | Seniority tier | `Mid` |
| `data_quality_quarantine` | `education_level` | `VARCHAR(40)` | Education credential | `PhD` |
| `data_quality_quarantine` | `employment_type` | `VARCHAR(30)` | Employment category | `Full-Time` |
| `data_quality_quarantine` | `location` | `VARCHAR(60)` | Campus/location | `Main Campus` |
| `data_quality_quarantine` | `hire_date` | `DATE` | Start date (`YYYY-MM-DD`) | `2027-01-10` |
| `data_quality_quarantine` | `base_salary` | `INTEGER` | Base salary in USD | `86000` |
| `data_quality_quarantine` | `bonus` | `INTEGER` | Bonus in USD | `2000` |
| `data_quality_quarantine` | `record_updated_at` | `TIMESTAMP` | Source update timestamp | `2026-12-10T10:00:00` |
| `data_quality_quarantine` | `issue_code` | `VARCHAR(50)` | Quarantine reason code | `FUTURE_HIRE_DATE`, `EXACT_DUPLICATE_EMPLOYEE_ID`, `CONFLICTING_DUPLICATE_EMPLOYEE_ID`, `INVALID_COMPENSATION`, `MALFORMED_RECORD`, `UNKNOWN_DEPARTMENT`, `INVALID_DOMAIN_VALUE` |
| `data_quality_quarantine` | `resolution_note` | `VARCHAR(500)` | Human-readable audit explanation | `hire_date 2027-01-10 exceeds as_of_date 2026-12-15` |
| `data_quality_log` | `issue` | `VARCHAR(80)` | Data-quality issue identifier | `CONFLICTING_DUPLICATE_EMPLOYEE_ID` |
| `data_quality_log` | `rule_applied` | `VARCHAR(255)` | One-line remediation rule description | `Keep row with latest record_updated_at; quarantine superseded rows.` |
| `data_quality_log` | `rows_affected` | `INTEGER` | Count of rows modified or quarantined | `5` |
