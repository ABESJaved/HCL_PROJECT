# HCL_PROJECT — Salary and Hiring Trends by Department (HR & Education)

End-to-end HR & Education compensation and hiring analytics project featuring **Project Synopsis & SRS**, **Excel-ready Data Dictionary**, **Python & Pandas data cleaning (`data_quality_log.csv`)**, **Star-Schema modeling (SQLite & Oracle)**, **10 SQL analytical queries (`RANK`, `DENSE_RANK`, `CASE`, `LAG`)**, **SQL-vs-manual calculation verification**, **4 PNG and SVG charts & `kpis.json`**, **Google Colab Jupyter notebook**, **Streamlit dashboard**, and **Power BI assets** (DAX, Power Query M, 3-page + drill-through build guide, and interactive HTML preview).

---

## Project Deliverables Checklist (P1–P13)

| Item | Deliverable | Location | Status |
|---|---|---|---|
| **P1** | Problem Statement (3 sentences), 4 Objectives, 5 Business Questions & KPIs | [`docs/01_problem_statement_and_kpis.md`](docs/01_problem_statement_and_kpis.md) | Complete |
| **P2** | One-Page Project Synopsis & 6-Week Plan | [`docs/00_project_synopsis.md`](docs/00_project_synopsis.md) | Complete |
| **P3** | Software Requirements Specification (`FR1..`, `NFR1..`) | [`docs/00_srs.md`](docs/00_srs.md) | Complete |
| **P4** | Reproducible Synthetic Dataset (`SEED=42`, 216 rows + DQ edge cases) | [`scripts/generate_dataset.py`](scripts/generate_dataset.py) | Complete |
| **P5** | Data Dictionary (Markdown & Excel-ready CSV) | [`docs/02_data_dictionary.md`](docs/02_data_dictionary.md) / [`docs/data_dictionary.csv`](docs/data_dictionary.csv) | Complete |
| **P6** | Python & Pandas Cleaning + `data_quality_log.csv` + Quarantine | [`scripts/clean_hr_data.py`](scripts/clean_hr_data.py) / [`scripts/clean_hr_data_pandas.py`](scripts/clean_hr_data_pandas.py) | Complete |
| **P7** | Star-Schema DDL (SQLite & Oracle) + draw.io ER Guide | [`sql/schema_sqlite.sql`](sql/schema_sqlite.sql) / [`docs/02_star_schema_diagram.md`](docs/02_star_schema_diagram.md) | Complete |
| **P8** | SQLite Loader, Views & 10 Business-Question SQL Queries (`RANK`, `DENSE_RANK`, `LAG`, `CASE`) | [`scripts/run_sqlite_pipeline.py`](scripts/run_sqlite_pipeline.py) / [`sql/queries_sqlite.sql`](sql/queries_sqlite.sql) / [`sql/views_sqlite.sql`](sql/views_sqlite.sql) | Complete (`reports/sql_outputs/*.csv`) |
| **P9** | KPIs (`reports/kpis.json`) & 4 Titled Charts (PNG + SVG) | [`scripts/generate_analysis_and_charts.py`](scripts/generate_analysis_and_charts.py) / [`scripts/render_charts_svg.py`](scripts/render_charts_svg.py) | Complete |
| **P10** | Google Colab-Ready Jupyter Notebook (Markdown before every code cell) | [`notebooks/01_hr_salary_cleaning_and_eda.ipynb`](notebooks/01_hr_salary_cleaning_and_eda.ipynb) | Complete |
| **P11** | Streamlit Interactive Dashboard (`app/streamlit_app.py` + `app/dashboard_logic.py`) | [`app/streamlit_app.py`](app/streamlit_app.py) | Complete |
| **P12–P13** | Power BI Model, DAX (with 1-line explanations), 3-Page + Drill-Through Guide & Preview | [`powerbi/POWER_BI_DASHBOARD_GUIDE.md`](powerbi/POWER_BI_DASHBOARD_GUIDE.md) / [`powerbi/dashboard_preview.html`](powerbi/dashboard_preview.html) | Complete |
| **QA & Reports** | Data-Quality Report, Insights Summary, Demo Script, CI & Automated Test Suite | [`docs/03_data_quality_report.md`](docs/03_data_quality_report.md) / [`tests/`](tests/test_pipeline.py) | Passing |

## Data Privacy & Scope

The checked-in employee dataset is synthetic and contains no real workforce records. Do not commit identifiable HR data; keep any authorized private inputs in a local, ignored directory and out of version control.

---

## Verified Key Findings (As of `2026-12-15`)

- **Data Cleansing (`216` raw -> `200` active, `16` quarantined):**
  - `5` exact duplicate `employee_id` rows removed (`$367,000` double-count prevented).
  - `5` conflicting duplicate `employee_id` rows resolved by keeping the latest `record_updated_at` (`2026-11-01`).
  - `6` future hire dates (`2027-01` to `2027-06`, `$533,000`) quarantined from active payroll and historical trends.
  - `34` inconsistent department names standardized and `4` blank `education_level` values mapped to `'Unspecified'`.
- **Department Rankings & Averages (SQL `AVG` == Manual `sum/count`, `0.0000` diff):**
  1. **Academic Instruction** (`36` HC): `$102,388.89`
  2. **Educational Technology** (`34` HC): `$95,132.35`
  3. **Institutional Research** (`32` HC): `$88,531.25`
  4. **Finance & Grants** (`32` HC): `$87,218.75`
  5. **Student Services** (`36` HC): `$78,375.00`
  6. **Human Resources** (`30` HC): `$77,333.33`
- **Ties in Salary:** `27` within-department salary tie groups (`144` employee rows where `RANK()` diverges from `DENSE_RANK()`).

---

## Quickstart

```powershell
# Recommended: Run the full zero-dependency pipeline in one command
python scripts/run_pipeline.py --as-of-date 2026-12-15

# Or run individual stages:
# 1. Clean raw data & export Star Schema CSVs + data_quality_log.csv
python scripts/clean_hr_data.py --as-of-date 2026-12-15

# 2. Build SQLite Star Schema DB, apply views & export all 10 analytical SQL queries
python scripts/run_sqlite_pipeline.py

# 3. Verify SQL RANK / DENSE_RANK & averages against manual calculations
python scripts/verify_calculations.py

# 4. Compute reports/kpis.json and render 4 charts (--format png, svg, or both)
python scripts/generate_analysis_and_charts.py --format svg

# 5. Verify documentation metrics match generated artifacts
python scripts/check_docs_sync.py

# 6. Run automated unit, contract, and reproducibility test suite
python -m unittest discover -s tests -v

# 7. Optional: launch Streamlit dashboard (requires streamlit, pandas)
pip install -r requirements.txt
streamlit run app/streamlit_app.py
```

### Google Colab
Upload or clone this repository inside [Google Colab](https://colab.research.google.com/) and open `notebooks/01_hr_salary_cleaning_and_eda.ipynb`.

### Oracle Database Execution Order
1. `@sql/01_ddl_star_schema.sql`
2. `sqlldr userid=<user>/<pass>@<tns> control=sql/hr_salaries_raw.ctl log=logs/hr_salaries_raw.log bad=logs/hr_salaries_raw.bad discard=logs/hr_salaries_raw.dsc`
3. `@sql/02_load_data.sql`
4. `@sql/04_reporting_views.sql`
5. `@sql/03_analysis_queries.sql`
