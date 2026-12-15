# 01 — Problem Statement and KPI Definitions

## 1. Business Problem Statement

An education and higher-ed administration organization operating across six core departments (**Academic Instruction**, **Educational Technology**, **Institutional Research**, **Student Services**, **Finance & Grants**, and **Human Resources**) needs reliable, auditable visibility into department compensation equity, salary band distribution, and monthly hiring velocity.

Raw HR exports frequently contain data-quality defects that distort executive metrics if loaded directly into BI dashboards:
- **Duplicate `employee_id` records** (both exact re-exports and stale historical salary snapshots alongside updated records) inflate headcount and skew department payroll totals.
- **Future-dated hires** (accepted offers with `hire_date > 2026-12-15`) distort active payroll averages and create artificial spikes in historical hiring trends.
- **Inconsistent department naming** (leading/trailing spaces, mixed casing) fractures `GROUP BY` aggregations.
- **Salary ties within departments** cause naive sorting or `ROW_NUMBER()` ranking to break ties arbitrarily rather than distinguishing gap-based ranking (`RANK()`) from gapless tiering (`DENSE_RANK()`).

### Project Objective
Build a reproducible end-to-end analytics pipeline using **Python**, **Oracle SQL**, and **Power BI** that:
1. Cleans, normalizes, deduplicates, and quarantines defective HR records while preserving a full audit trail.
2. Models compensation and hiring history in a normalized **Star Schema** (`fact_employee_compensation` + `dim_department`, `dim_salary_band`, `dim_date`).
3. Computes department salary averages, `RANK()` / `DENSE_RANK()` rankings, salary band distributions, and monthly hiring trends in **Oracle SQL** and verifies every department average against independent manual calculations.
4. Delivers an executive BI dashboard design with department/level slicers, drill-down hierarchies, and salary band visuals.

---

## 2. Formal KPI Definitions

| KPI Name | Business Definition | Formula / SQL / DAX Logic | Grain | Acceptance Target |
|---|---|---|---|---|
| **Active Headcount** | Count of unique, validated employees with `hire_date <= as_of_date` (`2026-12-15`) | `COUNT(DISTINCT employee_id)` | Organization / Dept / Band | Exact match to deduplicated clean dataset (`200`) |
| **Average Base Salary** | Mean annual base salary per employee | `ROUND(AVG(base_salary), 2)` = `SUM(base_salary) / COUNT(*)` | Department / Job Level / Band | `<= $0.01` difference vs manual calculation (`0.00` achieved) |
| **Total Base Payroll** | Sum of annual base salaries for active employees | `SUM(base_salary)` | Organization / Dept | Exact sum (`$17,686,000`) |
| **Total Compensation** | Sum of base salary plus annual bonus | `SUM(base_salary + bonus)` | Organization / Dept | Exact sum (`$18,443,500`) |
| **Dept Salary Rank (`RANK`)** | Rank of department or employee descending by salary, leaving gaps after ties (e.g., `1, 2, 2, 4`) | `RANK() OVER (PARTITION BY dept ORDER BY base_salary DESC)` | Department / Employee | Matches manual tie-aware positional rank |
| **Dept Salary Dense Rank (`DENSE_RANK`)** | Gapless tier rank descending by salary (e.g., `1, 2, 2, 3`) | `DENSE_RANK() OVER (PARTITION BY dept ORDER BY base_salary DESC)` | Department / Employee | Matches manual distinct-tier rank |
| **Salary Band Share (%)** | Share of department headcount falling into each of 5 standardized pay bands | `COUNT(emp in band) / COUNT(emp in dept)` | Department x Salary Band | Sums to `100.0%` per department |
| **Monthly Hires** | Count of validated employees hired in calendar month `YYYY-MM` | `COUNT(*) GROUP BY TO_CHAR(hire_date, 'YYYY-MM')` | Month / Dept x Month | Excludes future hires (`> 2026-12-15`) |
| **Cumulative Hires** | Running total of validated hires through month `t` | `SUM(COUNT(*)) OVER (ORDER BY TRUNC(hire_date, 'MM'))` | Month | Ends at `200` on `2026-12` |
| **Quarantine Rate (%)** | Share of raw ingested rows rejected or superseded by DQ rules | `quarantined_rows / raw_rows * 100` | Ingestion Batch | `16 / 216 = 7.41%` documented |

---

## 3. Standardized Salary Bands

| Band Key | Band Label | Min Base Salary | Max Base Salary |
|---:|---|---:|---:|
| 1 | `Band 1: < $60k` | `$0` | `$59,999` |
| 2 | `Band 2: $60k - $84.9k` | `$60,000` | `$84,999` |
| 3 | `Band 3: $85k - $109.9k` | `$85,000` | `$109,999` |
| 4 | `Band 4: $110k - $134.9k` | `$110,000` | `$134,999` |
| 5 | `Band 5: >= $135k` | `$135,000` | Unbounded |
