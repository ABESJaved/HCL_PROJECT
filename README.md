<<<<<<< HEAD
# Salary and Hiring Trends by Department (HR & Education)

End-to-end HR & Education compensation and hiring analytics project featuring **Python data cleaning**, **Star-Schema modeling**, **Oracle SQL (`RANK`, `DENSE_RANK`, views, DDL/load)**, **SQL-vs-manual calculation verification**, **Data-Quality & Executive Insights reports**, and **Power BI dashboard assets** (DAX, Power Query M, build guide, and interactive HTML preview).

---

## Project Architecture & Deliverables

| Deliverable | Location | Status |
|---|---|---|
| **Problem Statement & KPI Definitions** | [`docs/01_problem_statement_and_kpis.md`](docs/01_problem_statement_and_kpis.md) | Complete |
| **ER / Star-Schema Diagram** | [`docs/02_star_schema_diagram.md`](docs/02_star_schema_diagram.md) | Complete |
| **Python Cleaning Script** | [`scripts/clean_hr_data.py`](scripts/clean_hr_data.py) | Complete & Executed |
| **Jupyter Notebook (EDA & Cleaning)** | [`notebooks/01_hr_salary_cleaning_and_eda.ipynb`](notebooks/01_hr_salary_cleaning_and_eda.ipynb) | Complete |
| **Oracle SQL Scripts (DDL, Load, Queries, Views)** | [`sql/`](sql/01_ddl_star_schema.sql) | Complete (`01`–`04` + `.ctl`) |
| **SQL vs Manual Calculation Verifier** | [`scripts/verify_calculations.py`](scripts/verify_calculations.py) | Verified (`0.0000` diff) |
| **Data-Quality Report** | [`docs/03_data_quality_report.md`](docs/03_data_quality_report.md) | Complete |
| **Executive Insights Summary** | [`docs/04_insights_summary.md`](docs/04_insights_summary.md) | Complete |
| **Power BI Assets (DAX, M, Guide, Preview)** | [`powerbi/`](powerbi/POWER_BI_DASHBOARD_GUIDE.md) | Guide + DAX + M + Interactive HTML Preview (`.pbix` built in Power BI Desktop) |
| **Demo Video Script** | [`docs/05_demo_video_script.md`](docs/05_demo_video_script.md) | Complete (script ready for screen recording) |
| **Automated Unit Tests** | [`tests/test_pipeline.py`](tests/test_pipeline.py) | Passing |

---

## Verified Key Findings (As of `2026-12-15`)

- **Data Cleansing (`216` raw -> `200` active, `16` quarantined):**
  - `5` exact duplicate `employee_id` rows removed.
  - `5` conflicting duplicate `employee_id` rows resolved by keeping the latest `record_updated_at` (`2026-11-01`).
  - `6` future hire dates (`2027-01` to `2027-06`) quarantined from active payroll and historical trends.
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

## Repository Structure

```text
.
├── data/
│   ├── raw/hr_education_salaries_raw.csv
│   └── processed/
│       ├── hr_salaries_clean.csv
│       ├── dim_department.csv
│       ├── dim_salary_band.csv
│       ├── dim_date.csv
│       ├── fact_employee_compensation.csv
│       ├── data_quality_quarantine.csv
│       ├── cleaning_summary.json
│       └── verified_metrics.json
├── docs/
│   ├── 01_problem_statement_and_kpis.md
│   ├── 02_star_schema_diagram.md
│   ├── 03_data_quality_report.md
│   ├── 04_insights_summary.md
│   └── 05_demo_video_script.md
├── notebooks/
│   └── 01_hr_salary_cleaning_and_eda.ipynb
├── powerbi/
│   ├── POWER_BI_DASHBOARD_GUIDE.md
│   ├── dax_measures.dax
│   ├── power_query_m_transforms.m
│   └── dashboard_preview.html
├── scripts/
│   ├── generate_dataset.py
│   ├── clean_hr_data.py
│   ├── verify_calculations.py
│   └── build_dashboard_preview.py
├── sql/
│   ├── 01_ddl_star_schema.sql
│   ├── 02_load_data.sql
│   ├── 03_analysis_queries.sql
│   ├── 04_reporting_views.sql
│   └── hr_salaries_raw.ctl
└── tests/
    └── test_pipeline.py
```

---

## Quickstart (Zero External Dependencies)

All Python scripts run on the Python standard library (`csv`, `sqlite3`, `decimal`, `json`, `unittest`):

```powershell
# 1. Regenerate raw dataset (optional, already committed)
python scripts/generate_dataset.py

# 2. Clean raw data & export Star Schema CSVs + quarantine audit log
python scripts/clean_hr_data.py --as-of-date 2026-12-15

# 3. Verify SQL window functions (RANK / DENSE_RANK) & averages against manual calculation
python scripts/verify_calculations.py

# 4. Run full automated unit test suite
python -m unittest discover -s tests -v
```

### Oracle Database Execution Order
Run the scripts in `sql/` against Oracle 19c / 21c / 23ai:
1. `@sql/01_ddl_star_schema.sql`
2. `sqlldr userid=<user>/<pass>@<tns> control=sql/hr_salaries_raw.ctl`
3. `@sql/02_load_data.sql`
4. `@sql/04_reporting_views.sql`
5. `@sql/03_analysis_queries.sql`

### Power BI Dashboard (`.pbix`)
- Open [`powerbi/dashboard_preview.html`](powerbi/dashboard_preview.html) in any browser to test slicers, department drill-down, salary bands, `RANK` vs `DENSE_RANK` tables, and monthly hiring trends immediately.
- Follow [`powerbi/POWER_BI_DASHBOARD_GUIDE.md`](powerbi/POWER_BI_DASHBOARD_GUIDE.md) using [`power_query_m_transforms.m`](powerbi/power_query_m_transforms.m) and [`dax_measures.dax`](powerbi/dax_measures.dax) in Power BI Desktop to save the final `.pbix` file.
=======
# HCL_PROJECT
>>>>>>> 56dd543d15677ffd7127f618e09b13aa9ed5a5d0
