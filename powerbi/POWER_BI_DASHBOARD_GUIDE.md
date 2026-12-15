# Power BI Dashboard Build Guide (`.pbix`)

This guide provides the exact data model, relationships, DAX measures, slicers, drill-down hierarchies, and visual layout to assemble the **Salary and Hiring Trends by Department** Power BI dashboard (`.pbix`) using Power BI Desktop.

> **Interactive Preview Available:** Open [`powerbi/dashboard_preview.html`](dashboard_preview.html) in any browser for an interactive HTML/SVG preview of the exact dashboard layout and verified dataset metrics.

---

## 1. Data Sources (Star Schema)

Connect Power BI Desktop either to:
- **Option A (Local Processed CSVs):** `data/processed/dim_department.csv`, `dim_salary_band.csv`, `dim_date.csv`, `fact_employee_compensation.csv` using [`power_query_m_transforms.m`](power_query_m_transforms.m).
- **Option B (Oracle Database Views):** Connect via **Oracle Database** connector to `VW_DEPT_SALARY_SUMMARY`, `VW_EMPLOYEE_SALARY_RANKS`, `VW_MONTHLY_HIRING_TRENDS`, and `VW_SALARY_BAND_DISTRIBUTION` (or import the 4 star-schema tables directly).

### Star-Schema Relationships (Model View)
| From Table (Many) | Column | To Table (One) | Column | Cardinality | Filter Direction |
|---|---|---|---|---|---|
| `fact_employee_compensation` | `department_key` | `dim_department` | `department_key` | Many-to-One (`*:1`) | Single |
| `fact_employee_compensation` | `salary_band_key` | `dim_salary_band` | `salary_band_key` | Many-to-One (`*:1`) | Single |
| `fact_employee_compensation` | `hire_date_key` | `dim_date` | `date_key` | Many-to-One (`*:1`) | Single |

### Sorting & Date Table Configuration
1. Select `dim_salary_band[salary_band_label]` -> **Sort by column** -> `dim_salary_band[band_sort_order]`.
2. Select `dim_date[year_month]` -> **Sort by column** -> `dim_date[year_num]` or add a numeric `YYYYMM` sort column.
3. Mark `dim_date` as the **Date Table** using `dim_date[full_date]`.

---

## 2. Hierarchies (for Drill-Down)

Create two drill-down hierarchies in the Data pane:
1. **Department Drill-Down Hierarchy** (in `dim_department` / `fact_employee_compensation`):
   - Level 1: `dim_department[department_group]`
   - Level 2: `dim_department[department_name]`
   - Level 3: `fact_employee_compensation[job_level]`
   - Level 4: `fact_employee_compensation[job_title]`
2. **Hire Date Drill-Down Hierarchy** (in `dim_date`):
   - Level 1: `dim_date[year_num]`
   - Level 2: `dim_date[quarter_label]`
   - Level 3: `dim_date[year_month]`

---

## 3. DAX Measures

Create a dedicated `_Measures` table (`Enter Data` -> blank table) and paste all measures from [`powerbi/dax_measures.dax`](dax_measures.dax).

Format currency measures (`Avg Base Salary`, `Median Base Salary`, `Total Base Payroll`, `Avg Total Compensation`) as `$#,##0.00` (or `$#,##0`).

---

## 4. Dashboard Pages, Slicers, and Visuals

### Global Slicer Panel (Synced across all 3 pages)
- **Department** (`dim_department[department_name]`) — Multi-select dropdown
- **Job Level** (`fact_employee_compensation[job_level]`) — Horizontal tile slicer
- **Employment Type** (`fact_employee_compensation[employment_type]`) — Dropdown
- **Education Level** (`fact_employee_compensation[education_level]`) — Dropdown
- **Hire Year** (`dim_date[year_num]`) — Tile slicer

### Page 1: Executive Salary & Rank Overview
1. **Top KPI Cards (4):**
   - `Active Headcount` (`200`)
   - `Avg Base Salary` (`$88,430.00`)
   - `Total Base Payroll` (`$17,686,000`)
   - `Total Compensation` (`$18,443,500`)
2. **Clustered Bar Chart — Department Average Salary & Rank:**
   - Y-Axis: Department Drill-Down Hierarchy (`department_group` -> `department_name` -> `job_level`)
   - X-Axis: `[Avg Base Salary]`
   - Tooltips: `[Active Headcount]`, `[Dept Avg Salary Rank]`, `[Median Base Salary]`, `[Total Base Payroll]`
3. **Table Visual — Department Ranking Summary:**
   - Columns: `department_name`, `[Active Headcount]`, `[Avg Base Salary]`, `[Min Base Salary]`, `[Max Base Salary]`, `[Dept Avg Salary Rank]`, `[Dept Avg Salary Dense Rank]`.

### Page 2: Salary Band Visuals & Tie-Aware Employee Ranking
1. **100% Stacked Bar Chart — Salary Band Mix by Department:**
   - Y-Axis: `dim_department[department_name]`
   - X-Axis: `[Active Headcount]`
   - Legend: `dim_salary_band[salary_band_label]` (sorted `$60k` -> `>= $135k`)
2. **Column Chart — Organization Headcount by Salary Band:**
   - X-Axis: `dim_salary_band[salary_band_label]`
   - Y-Axis: `[Active Headcount]`
   - Tooltips: `[Headcount % of Selected Scope]`, `[Avg Base Salary]`
3. **Table Visual — Employee Salary Ranking (`RANK` vs `DENSE_RANK`):**
   - Columns: `department_name`, `employee_id`, `full_name`, `job_title`, `base_salary`, `[Employee Salary Rank in Dept]`, `[Employee Salary Dense Rank in Dept]`
   - Conditional formatting: Highlight rows where `[Employee Salary Rank in Dept] <> [Employee Salary Dense Rank in Dept]` or inspect tied salaries cleanly.

### Page 3: Monthly Hiring Trends & Data Quality Summary
1. **Line & Clustered Column Chart — Monthly Hiring Trend:**
   - X-Axis: Hire Date Drill-Down Hierarchy (`year_num` -> `quarter_label` -> `year_month`)
   - Column Y-Axis: `[Monthly Hires]`
   - Line Y-Axis: `[Cumulative Hires]`
2. **Area / Line Chart — Monthly Hires by Department:**
   - X-Axis: `dim_date[year_month]`
   - Y-Axis: `[Monthly Hires]`
   - Legend: `dim_department[department_name]`
3. **Data Quality Audit Card / Table (from `data_quality_quarantine.csv`):**
   - Shows quarantined counts (`5` Exact Duplicates, `5` Conflicting Duplicates, `6` Future Hire Dates) so stakeholders can audit exclusions directly inside the report.
