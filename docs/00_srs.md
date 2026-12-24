# Software Requirements Specification (SRS)
**Project:** Salary and Hiring Trends by Department (HR & Education)  
**Version:** 1.0  
**Reference Cutoff Date:** `2026-12-15`

---

## 1. Introduction

### 1.1 Purpose
This document specifies the functional, non-functional, data, and acceptance requirements for the **Salary and Hiring Trends by Department** analytics system. It serves as the engineering contract across Python data preparation, SQL warehousing (SQLite and Oracle), automated verification, and interactive BI reporting (Power BI, Streamlit, and Google Colab).

### 1.2 Scope
The system ingests raw HR & Education employee salary records (`216` raw rows), applies deterministic cleansing and quarantine rules, loads a 4-table Star Schema (`dim_department`, `dim_salary_band`, `dim_date`, `fact_employee_compensation`), executes analytical SQL queries (`RANK`, `DENSE_RANK`, `LAG`, `CASE`), and exposes KPIs, PNG charts, and interactive dashboards.

---

## 2. Overall Description

### 2.1 Target Users
- **HR Compensation Analysts:** Audit department pay equity, salary band distribution, and tied compensation ranks.
- **Department Heads & Deans:** Track monthly hiring velocity, department payroll, and job-level salary ranges.
- **Data / BI Engineers:** Maintain reproducible Python ETL scripts, Oracle/SQLite schemas, and automated verification tests.

### 2.2 Assumptions
- `AS_OF_DATE` for separating active employees from future pipeline offers defaults to `2026-12-15` (configurable via CLI flag).
- All monetary amounts (`base_salary`, `bonus`, `total_compensation`) are reported in USD on an annualized full-rate basis.
- When conflicting duplicate `employee_id` rows exist, the row with the latest `record_updated_at` timestamp is authoritative.

### 2.3 Constraints
- Core CLI cleaning, SQLite loading, and verification scripts must run with **zero external third-party dependencies** locally (Python 3.10+ standard library) while remaining compatible with `pandas`/`matplotlib`/`streamlit` in Google Colab or virtual environments.
- No raw row may be silently discarded; every excluded record must appear in `data_quality_quarantine.csv` and `data_quality_log.csv`.
- Binary `.pbix` files require Microsoft Power BI Desktop on Windows; therefore, DAX, Power Query M, build instructions, and an offline HTML preview are maintained in source control alongside `.pbix` steps.

---

## 3. Functional Requirements

| ID | Requirement | Priority |
|---|---|---|
| **FR1** | The dataset generator (`scripts/generate_dataset.py`) shall deterministically (`SEED=42`) produce `data/raw/hr_education_salaries_raw.csv` containing duplicate employee IDs, salary ties, inconsistent department casing, blank education levels, and future hire dates. | High |
| **FR2** | The Python cleaning script (`scripts/clean_hr_data.py`) shall normalize department casing/whitespace and impute blank `education_level` values as `'Unspecified'`. | High |
| **FR3** | The cleaning script shall deduplicate `employee_id` records by removing exact copies and retaining only the newest `record_updated_at` row for conflicting duplicates. | High |
| **FR4** | The cleaning script shall exclude records with `hire_date > as_of_date`, invalid compensation, or normalized text exceeding database character limits from active fact outputs and write all excluded rows to `data_quality_quarantine.csv` plus a rule-level summary in `data_quality_log.csv`. | High |
| **FR5** | The pipeline shall export Star-Schema CSVs (`dim_department.csv`, `dim_salary_band.csv`, `dim_date.csv`, `fact_employee_compensation.csv`) into both `data/processed/` and `data/clean/`. | High |
| **FR6** | The SQL layer shall provide both SQLite DDL (`sql/schema_sqlite.sql`) and Oracle DDL/load/views (`sql/01`–`04`) enforcing primary keys, foreign keys, unique constraints, and check constraints. | High |
| **FR7** | The SQL loader & query runner (`scripts/run_sqlite_pipeline.py`) shall build the SQLite DB from `sql/schema_sqlite.sql`, apply reporting views (`sql/views_sqlite.sql`), execute all 10 analytical queries in `sql/queries_sqlite.sql` (using `JOIN`, `GROUP BY`, `CASE`, `RANK`, `DENSE_RANK`, and `LAG` with a continuous monthly spine), and export each result to `reports/sql_outputs/*.csv`. | High |
| **FR8** | The verification script (`scripts/verify_calculations.py`) shall compare SQL department average salaries and within-department `RANK` / `DENSE_RANK` values against independent manual Python calculations and fail on any discrepancy `> $0.01`. | High |
| **FR9** | The analysis script (`scripts/generate_analysis_and_charts.py`) shall compute KPIs into `reports/kpis.json` and generate 4 titled, labeled charts in `reports/charts/` (PNG and/or stdlib SVG). | Medium |
| **FR10** | The Jupyter notebook (`notebooks/01_hr_salary_cleaning_and_eda.ipynb`) shall run end-to-end in Google Colab with explanatory markdown before every code cell and cite verified insights. | Medium |
| **FR11** | The Streamlit app (`app/streamlit_app.py`) shall provide sidebar filters, 4 KPI tiles, 3 reactive charts, and a data-source caption. | Medium |
| **FR12** | Power BI documentation (`powerbi/POWER_BI_DASHBOARD_GUIDE.md`) and scripts (`dax_measures.dax`, `power_query_m_transforms.m`, `dashboard_preview.html`) shall specify star-schema relationships, a marked date table, 3 pages, slicers, and a drill-through page. | Medium |

---

## 4. Non-Functional Requirements

| ID | Requirement | Measurement Method |
|---|---|---|
| **NFR1** | **Reproducibility:** Repeated runs with the same raw input and `as_of_date` must produce byte-identical processed CSVs and KPI JSONs. | Diff/checksum comparison across consecutive runs; unit test assertions in `tests/test_pipeline.py`. |
| **NFR2** | **Numerical Accuracy:** Department average salaries and payroll totals in SQL must match manual arithmetic. | Automated `Decimal` assertion (`abs(sql_avg - manual_avg) <= 0.01`) in `verify_calculations.py`. |
| **NFR3** | **Auditability:** 100% of row drops/modifications must be traceable. | Check `raw_rows == clean_rows + quarantined_rows` (`216 == 200 + 16`) and verify `data_quality_log.csv`. |
| **NFR4** | **Performance:** Full Python cleaning, SQLite load, 10 SQL exports, and unit tests must complete rapidly on standard hardware. | Measure command wall-clock duration (`< 10 seconds` end-to-end). |
| **NFR5** | **Portability:** Core pipeline must run on Windows/Linux without proprietary DB licenses and notebook must run in Google Colab. | Execute `clean_hr_data.py`, `run_sqlite_pipeline.py`, and `unittest` locally; validate `.ipynb` JSON schema v4. |
| **NFR6** | **Accessibility & Visual Readability:** Charts and BI layouts must use high-contrast, colorblind-safe palettes and labeled axes. | Inspect generated PNGs and verify color contrast guidelines in `POWER_BI_DASHBOARD_GUIDE.md`. |

---

## 5. Data Requirements

- **Raw Input:** `data/raw/hr_education_salaries_raw.csv` (`216` rows, UTF-8 CSV, 12 columns).
- **Cleaned Fact & Dimensions:** `200` active employees, `6` departments, `5` salary bands, `180` unique hire dates (`2024-01` to `2026-12`).
- **Referential Integrity:** Every `department_key`, `salary_band_key`, and `hire_date_key` in `fact_employee_compensation` must resolve to a valid primary key in its respective dimension table; `base_salary > 0`, `bonus >= 0`, `employee_id` unique.

---

## 6. Acceptance Criteria

1. Running `python scripts/clean_hr_data.py` produces `200` clean rows, `16` quarantined rows, and `data_quality_log.csv` with explicit counts per rule.
2. Running `python scripts/verify_calculations.py` outputs `0.0000` difference between SQL and manual department averages across all 6 departments.
3. Running `python scripts/run_sqlite_pipeline.py` populates `data/hr_analytics.db`, creates 6 reporting views, and writes all 10 query result CSVs to `reports/sql_outputs/`.
4. Running `python scripts/generate_analysis_and_charts.py` writes `reports/kpis.json` and 4 non-empty PNG files in `reports/charts/`.
5. Running `python -m unittest discover -s tests -v` passes all automated tests with exit code `0`.
