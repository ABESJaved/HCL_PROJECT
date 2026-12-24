# 03 — Data-Quality Report

**Dataset:** `data/raw/hr_education_salaries_raw.csv`  
**Reference As-Of Cutoff Date:** `2026-12-15`  
**Pipeline Script:** [`scripts/clean_hr_data.py`](../scripts/clean_hr_data.py)  
**Quarantine Output:** [`data/processed/data_quality_quarantine.csv`](../data/processed/data_quality_quarantine.csv)

---

## 1. Executive Summary of Ingestion & Cleansing

| Metric | Count | % of Raw | Disposition |
|---|---:|---:|---|
| **Raw Input Records** | **216** | 100.00% | Ingested from `hr_education_salaries_raw.csv` |
| **Validated Active Records** | **200** | 92.59% | Loaded into `fact_employee_compensation` |
| **Quarantined / Excluded Records** | **16** | 7.41% | Written to `data_quality_quarantine.csv` / `dq_quarantine_audit` |
| &nbsp;&nbsp;↳ `EXACT_DUPLICATE_EMPLOYEE_ID` | 5 | 2.31% | Exact duplicate rows removed |
| &nbsp;&nbsp;↳ `CONFLICTING_DUPLICATE_EMPLOYEE_ID` | 5 | 2.31% | Stale records superseded by newer `record_updated_at` |
| &nbsp;&nbsp;↳ `FUTURE_HIRE_DATE` | 6 | 2.78% | `hire_date > 2026-12-15` excluded from active analytics |
| &nbsp;&nbsp;↳ `INVALID_COMPENSATION` | 0 | 0.00% | Check enforced (`base_salary > 0`, `bonus >= 0`) |
| **In-Place Text Standardizations** | **38** | — | 34 department casing/whitespace fixes + 4 blank `education_level` -> `'Unspecified'` |

---

## 2. Detailed Edge-Case Documentation & Remediation

The cleaner also checks normalized text against the shared Oracle column limits before export. Rows that exceed a limit are written to quarantine with issue code `TEXT_TOO_LONG`; Oracle uses explicit character-length semantics so multibyte names follow the same character-count contract.

### Issue 1: Duplicate Employee IDs (10 Quarantined Rows)

#### 1A. Exact Duplicates (5 Rows)
Five `employee_id` values appeared twice with identical business attributes and timestamps:
- `EMP-1005` (Maya Cooper, Academic Instruction, `$61,000`)
- `EMP-1022` (Sophia Kulkarni, Academic Instruction, `$64,500`)
- `EMP-1051` (Leila Cooper, Educational Technology, `$122,500`)
- `EMP-1088` (Maya Morgan, Institutional Research, `$59,500`)
- `EMP-1130` (Priya Thompson, Student Services, `$59,500`)

**Impact if untreated:** Double-counts headcount (`+5`) and inflates payroll by `$367,000`.  
**Resolution rule:** Deterministic deduplication keeps 1 canonical row per `employee_id` and quarantines the copy under `EXACT_DUPLICATE_EMPLOYEE_ID`.

#### 1B. Conflicting Duplicates (5 Superseded Rows)
Five `employee_id` values appeared twice with different `base_salary` values and timestamps (`2025-06-15T08:00:00` vs `2026-11-01T14:30:00`):

| Employee ID | Name | Department | Quarantined Stale Salary | Retained Latest Salary |
|---|---|---|---:|---:|
| `EMP-1012` | Nora Brooks | Academic Instruction | `$140,000` | `$146,000` |
| `EMP-1038` | Claire Price | Educational Technology | `$56,000` | `$62,000` |
| `EMP-1072` | Nora Chen | Institutional Research | `$78,500` | `$84,500` |
| `EMP-1110` | Marcus Reed | Student Services | `$50,000` | `$56,000` |
| `EMP-1172` | Benjamin Brooks | Human Resources | `$62,500` | `$68,500` |

**Impact if untreated:** Retaining stale rows or averaging both versions understates department average salaries by `$6,000` on those records and creates duplicate employee keys.  
**Resolution rule:** Sort by `record_updated_at DESC, base_salary DESC` (matching Oracle SQL `ROW_NUMBER() OVER (PARTITION BY employee_id ORDER BY record_updated_at DESC, base_salary DESC)`), retain `rn = 1`, and quarantine superseded rows as `CONFLICTING_DUPLICATE_EMPLOYEE_ID`.

---

### Issue 2: Future Hire Dates (6 Quarantined Rows)

Six records have `hire_date` values in 2027, after the reporting cutoff `2026-12-15`:

| Employee ID | Name | Department | Future Hire Date | Base Salary |
|---|---|---|---:|---:|
| `EMP-1201` | Jordan Ellis | Academic Instruction | `2027-01-10` | `$86,000` |
| `EMP-1202` | Sienna Park | Educational Technology | `2027-02-01` | `$118,000` |
| `EMP-1203` | Devon Brooks | Institutional Research | `2027-03-15` | `$105,000` |
| `EMP-1204` | Meera Kapoor | Student Services | `2027-04-05` | `$54,000` |
| `EMP-1205` | Tariq Mansour | Finance & Grants | `2027-05-12` | `$79,000` |
| `EMP-1206` | Clara Lindqvist | Human Resources | `2027-06-20` | `$91,000` |

**Impact if untreated:** Pollutes active headcount (`206` instead of `200`), adds `$533,000` of uncommitted future payroll, and extends monthly hiring trend charts into 2027.  
**Resolution rule:** Filter `hire_date <= 2026-12-15` in both Python and Oracle SQL (`02_load_data.sql`) and log future hires in `dq_quarantine_audit` as `FUTURE_HIRE_DATE`.

---

### Issue 3: Ties in Base Salary (`RANK()` vs `DENSE_RANK()`)

Across the 200 active employees, **27 within-department salary tie groups** exist (affecting `144` employee rows where `RANK() <> DENSE_RANK()`). Examples verified by [`scripts/verify_calculations.py`](../scripts/verify_calculations.py):

| Department | Tied Base Salary | Tied Employees | `RANK()` | `DENSE_RANK()` | Next Distinct Salary `RANK()` vs `DENSE_RANK()` |
|---|---:|---:|---:|---:|---|
| Academic Instruction | `$152,000` | 2 | 4 | 4 | Next salary jumps to `RANK = 6` vs `DENSE_RANK = 5` |
| Academic Instruction | `$120,000` | 3 | 8 | 7 | Next salary jumps to `RANK = 11` vs `DENSE_RANK = 8` |
| Academic Instruction | `$115,000` | 3 | 11 | 8 | Next salary jumps to `RANK = 14` vs `DENSE_RANK = 9` |
| Educational Technology | `$128,000` | 2 | 4 | 4 | Next salary jumps to `RANK = 6` vs `DENSE_RANK = 5` |
| Student Services | `$60,000` | 4 | 24 | 22 | Next salary jumps to `RANK = 28` vs `DENSE_RANK = 23` |

**Resolution rule:** Expose **both** `RANK()` (positional rank with gaps) and `DENSE_RANK()` (gapless salary tier) in `03_analysis_queries.sql`, `04_reporting_views.sql`, and Power BI DAX (`SKIP` vs `DENSE`).

---

### Issue 4: Formatting & Missing Categorical Values (38 Records Normalized)
- **34 records** had leading/trailing whitespace or inconsistent casing in `department_name` (e.g., `"  human resources "`, `"ACADEMIC INSTRUCTION"`). Mapped to canonical names via `CANONICAL_DEPARTMENT_NAMES` and Oracle `CASE` normalization.
- **4 records** had blank `education_level` values. Imputed as `'Unspecified'` so dimension slicing never drops records into `(Blank)`.

---

## 3. SQL vs Manual Calculation Audit

All 6 department averages computed by SQL `AVG(base_salary)` matched independent manual Python arithmetic (`Decimal(sum) / Decimal(count)`) with **`0.0000` discrepancy** (verified via `scripts/verify_calculations.py`).
