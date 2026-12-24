# Project Synopsis — Salary and Hiring Trends by Department (HR & Education)

## Problem
Higher-education and HR teams rely on monthly HR salary exports to track department budgets, compensation fairness, and hiring speed. However, raw HR spreadsheets often contain duplicate employee IDs, outdated salary rows, messy department names, and future-dated 2027 job offers that make averages and hiring charts wrong. Without a clean pipeline and proper SQL ranking (`RANK` and `DENSE_RANK`), leadership cannot trust department comparisons or handle tied salaries accurately.

## Objectives
1. Clean raw HR salary data in Python and log every fix (`data_quality_log.csv`) and quarantined row (`data_quality_quarantine.csv`) without silently dropping records.
2. Design and populate a Star Schema database (SQLite for local execution and Oracle SQL scripts for enterprise deployment).
3. Compute department average salaries, `RANK` / `DENSE_RANK` salary rankings, salary band shares, and month-over-month hiring trends, verifying SQL results against manual Excel/Python calculations.
4. Build interactive reporting views across Excel, Power BI, Google Colab, and Streamlit so HR leaders can slice by department, job level, employment type, and year.

## Scope (In / Out)

### In Scope
- Cleaning and validating `216` raw HR & Education employee records (`2024-01` to `2027-06`, cutoff `2026-12-15`).
- Deduplicating exact and conflicting `employee_id` records using `record_updated_at`.
- Star-schema modeling (`fact_employee_compensation` + `dim_department`, `dim_salary_band`, `dim_date`).
- SQL analytics (`JOIN`, `GROUP BY`, `CASE`, `RANK`, `DENSE_RANK`, `LAG`) and manual average verification.
- Visual dashboards and reports (Power BI guide + DAX + preview, Streamlit app, Colab notebook, 4 PNG and SVG charts).

### Out of Scope
- Live integration with external Workday/Banner HRIS APIs or payroll disbursement systems.
- Personally identifiable sensitive HR records (SSNs, home addresses, performance review text).
- Predictive attrition machine learning or multi-currency tax/benefits modeling.

## Data Source
- **Primary Dataset (Synthetic, Reproducible):** Generated with fixed seed (`SEED = 42`) via `scripts/generate_dataset.py` into `data/raw/hr_education_salaries_raw.csv` (`216` rows, `12` columns) modeling 6 HR & Education departments with realistic salary bands and injected DQ edge cases.
- **Public Reference Alternatives (for benchmarking):**
  1. *IBM HR Analytics Employee Attrition & Performance* (Kaggle — [CC0 / DbCL](https://www.kaggle.com/datasets/pavansubhasht/ibm-hr-analytics-attrition-dataset))
  2. *Data Science / Tech & Education Salaries Dataset* (Kaggle — [CC0 Public Domain](https://www.kaggle.com/datasets/ruchi798/data-science-job-salaries))
  3. *U.S. OPM FedScope Employment & Salary Data* (Public Domain, U.S. Government — [opm.gov](https://www.opm.gov/data/datasets/))

## Tools
- **Python (pandas / stdlib / matplotlib / Streamlit)** — data generation, cleaning, Google Colab EDA, charts, and web app.
- **Excel** — data dictionary review, manual department average cross-checks, and CSV inspection.
- **SQLite & Oracle SQL** — Star Schema DDL, data load, analytical window queries, and reporting views.
- **Power BI Desktop** — Star-schema semantic model, DAX measures, slicers, drill-through, and 3-page dashboard.

## Deliverables
- Project Synopsis, SRS (`FR1..`, `NFR1..`), Problem Statement & KPI Definitions, and Excel-ready Data Dictionary.
- Python cleaning scripts, `data_quality_log.csv`, `data_quality_quarantine.csv`, and cleaned Star-Schema CSVs.
- Oracle SQL scripts (`01`–`04` + `.ctl`), SQLite schema & query runner (`reports/sql_outputs/*.csv`), and verification script.
- `reports/kpis.json`, 4 PNG and SVG charts, Google Colab Jupyter notebook, Streamlit app (`app/streamlit_app.py`), Power BI assets (`.dax`, `.m`, build guide, HTML preview), README, and demo video script.

## 6-Week Plan

| Week | Phase | Key Activities | Output Milestone |
|---|---|---|---|
| **Week 1** | Problem & Requirements | Define problem statement, 4 objectives, 5 business questions, synopsis, and SRS | `docs/00_project_synopsis.md`, `docs/00_srs.md`, `docs/01_problem_statement_and_kpis.md` |
| **Week 2** | Dataset & Data Dictionary | Generate raw HR dataset (`seed=42`) with DQ edge cases; build Excel-ready data dictionary | `data/raw/hr_education_salaries_raw.csv`, `docs/02_data_dictionary.md` |
| **Week 3** | Python Cleaning & Audit | Build cleaning pipeline, quarantine future hires/duplicates, log row counts | `scripts/clean_hr_data.py`, `data_quality_log.csv`, `data/clean/` & `data/processed/` |
| **Week 4** | Data Modeling & SQL | Create SQLite + Oracle Star Schema, load data, run 10 SQL queries (`RANK`, `DENSE_RANK`, `LAG`), verify manual math | `sql/*.sql`, `scripts/verify_calculations.py`, `reports/sql_outputs/*.csv` |
| **Week 5** | Analysis, Charts & Apps | Compute `reports/kpis.json`, export 4 PNG and SVG charts, build Colab notebook & Streamlit app | `reports/charts/*.png` and `reports/charts/*.svg`, `notebooks/*.ipynb`, `app/streamlit_app.py` |
| **Week 6** | Power BI, QA & Presentation | Assemble Power BI 3-page report (`.pbix`), run automated tests, finalize README & demo video | `powerbi/*`, `tests/test_pipeline.py`, GitHub repo & demo video |

## Expected Outcome
A verified, portfolio-ready HR & Education analytics solution where every department salary average matches manual calculations (`0.0000` discrepancy), salary ties are transparently ranked with both `RANK()` and `DENSE_RANK()`, 16 defective records are quarantined with clear audit rules, and decision-makers can explore hiring trends and salary bands interactively in Power BI, Streamlit, and Google Colab.
