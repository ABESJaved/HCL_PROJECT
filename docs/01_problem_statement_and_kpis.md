# 01 — Problem Statement, Objectives, Business Questions, and KPI Definitions

## 1. Concise Problem Statement (3 Sentences)

Higher-education and HR leadership need accurate visibility into salary distribution, compensation equity, and monthly hiring trends across six core departments, yet raw HR exports contain duplicate employee IDs, stale salary snapshots, inconsistent department names, and future-dated 2027 hires that distort headcount and payroll averages. Additionally, naive reporting fails to handle salary ties correctly or distinguish positional rankings (`RANK`) from contiguous compensation tiers (`DENSE_RANK`). This project builds a verified end-to-end analytics pipeline in Python, SQL (Oracle & SQLite), and Power BI/Streamlit to clean HR data with a full audit trail, validate department averages against manual arithmetic, and deliver interactive salary-band and hiring-trend dashboards.

## 2. Four Measurable Objectives

1. **100% Data-Quality Auditability:** Cleanse `216` raw HR records using Python, resolving all duplicate `employee_id` conflicts, standardizing department casing, and quarantining `100%` of future hire dates (`> 2026-12-15`) into a logged audit table (`data_quality_log.csv` and `data_quality_quarantine.csv`) without silently dropping rows.
2. **Zero-Discrepancy SQL Verification:** Model the cleaned dataset (`200` active employees) in a 4-table Star Schema (`fact_employee_compensation` + 3 dimensions) and verify that SQL `AVG(base_salary)` matches independent manual calculations within `<= $0.01` (`$0.0000` achieved across all 6 departments).
3. **Tie-Aware Compensation Ranking:** Implement and validate both `RANK()` and `DENSE_RANK()` window functions across all 6 departments and `27` within-department salary tie groups, documenting every divergence (`144` rows).
4. **Interactive Multi-Channel Reporting:** Deliver 4 publication-ready PNG charts, a Google Colab-ready Jupyter notebook, a Streamlit web app, and a 3-page Power BI dashboard design featuring slicers, drill-through, and salary-band visuals across `35` historical hire months (`2024-01` to `2026-12`).

## 3. Five Business Questions Answered

1. **Department Compensation & Ranking:** Which departments pay the highest and lowest average base salaries, and how do they rank (`RANK` vs `DENSE_RANK`) relative to the `$88,430.00` organization baseline?
2. **Within-Department Pay Equity & Ties:** How are individual employees ranked within each department when exact salary ties occur, and where do positional ranks (`RANK`) diverge from gapless salary tiers (`DENSE_RANK`)?
3. **Salary Band Concentration:** What percentage of each department's workforce falls into each of the five standardized compensation bands (`< $60k` through `>= $135k`)?
4. **Monthly Hiring Velocity & MoM Shifts:** How has monthly hiring volume evolved across `2024–2026` (using `LAG()` month-over-month deltas and cumulative headcount), and which months saw hiring peaks?
5. **Data-Quality Impact:** How much headcount (`16` rows) and payroll distortion (`$367,000` exact duplicates, `$30,000` stale salary deltas, `$533,000` future 2027 offers) would have polluted executive KPIs without automated cleaning?

---

## 4. Formal KPI Definitions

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

## 5. Standardized Salary Bands

| Band Key | Band Label | Min Base Salary | Max Base Salary |
|---:|---|---:|---:|
| 1 | `Band 1: < $60k` | `$0` | `$59,999` |
| 2 | `Band 2: $60k - $84.9k` | `$60,000` | `$84,999` |
| 3 | `Band 3: $85k - $109.9k` | `$85,000` | `$109,999` |
| 4 | `Band 4: $110k - $134.9k` | `$110,000` | `$134,999` |
| 5 | `Band 5: >= $135k` | `$135,000` | Unbounded |
