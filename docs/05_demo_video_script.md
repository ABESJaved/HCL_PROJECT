# 05 — Demo Video Script & Storyboard (3 Minutes)

Use this script when recording your 2–3 minute walkthrough video for the repository submission.

---

## Segment 1: Problem Statement & Data Quality (0:00 – 0:45)
- **On Screen:** Open `README.md` and `data/raw/hr_education_salaries_raw.csv`, then `data/processed/data_quality_quarantine.csv`.
- **Narration:**
  > "Hi everyone, this is Project 11: Salary and Hiring Trends by Department in the HR and Education domain. Raw HR exports often include duplicate employee IDs, future-dated offers, and inconsistent department formatting. Here we start with 216 raw records and show how our deterministic Python cleaning script (`clean_hr_data.py`) standardizes department names, resolves 5 exact and 5 conflicting duplicate employee IDs by latest timestamp, and quarantines 6 future 2027 hire dates into an audit log—leaving 200 validated active employees."

## Segment 2: Star Schema & Oracle SQL Window Functions (0:45 – 1:45)
- **On Screen:** Show `docs/02_star_schema_diagram.md`, `sql/01_ddl_star_schema.sql`, `sql/03_analysis_queries.sql`, and terminal output from `python scripts/verify_calculations.py`.
- **Narration:**
  > "Next, the cleaned data maps into a Star Schema with `fact_employee_compensation` and three dimensions: `dim_department`, `dim_salary_band`, and `dim_date`. In Oracle SQL (`03_analysis_queries.sql`), we calculate department salary averages and compare `RANK()` versus `DENSE_RANK()` across our 27 within-department salary tie groups—demonstrating how `RANK()` leaves positional gaps after ties while `DENSE_RANK()` keeps tiers contiguous. Running `verify_calculations.py` confirms 0.00 difference between SQL averages and independent manual calculations across all 6 departments."

## Segment 3: Dashboard Slicers, Drill-Down & Key Insights (1:45 – 3:00)
- **On Screen:** Open Power BI Desktop (`.pbix` built via `powerbi/POWER_BI_DASHBOARD_GUIDE.md`) or `powerbi/dashboard_preview.html` in the browser. Click Department bar to drill down into Job Levels, toggle Employment Type / Hire Year slicers, and point to the Salary Band stacked bars and Monthly Hiring Trend chart.
- **Narration:**
  > "Finally, in the dashboard we can slice by department, job level, employment type, and hire year, and click any department bar—such as Academic Instruction at `$102,389` average—to drill down into job levels. The salary band chart shows 69.5% of staff fall in Bands 2 and 3 (`$60k` to `$109.9k`), while the monthly hiring trend tracks all 200 hires across 2024 to 2026 without 2027 future-date distortion. Thanks for watching!"
