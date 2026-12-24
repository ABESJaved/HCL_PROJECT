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
2. Select `dim_date[year_month]` -> **Sort by column** -> add a calculated numeric column `YearMonthSort = dim_date[year_num] * 100 + dim_date[month_num]` (`YYYYMM`) so months sort chronologically instead of alphabetically or failing on non-unique `year_num`.
   - `dim_date` currently contains `180` distinct active hire dates (`2024-01` to `2026-12`). For continuous calendar intelligence (including zero-hire months such as `2026-09`), extend `dim_date` with a full daily spine if using `DATEADD`.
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


---

## 5. DAX Measure Summary (One-Line Explanations — P12)

| Measure | One-Line Explanation |
|---|---|
| `Active Headcount` | Counts validated active employees in the current filter context. |
| `Total Base Payroll` | Sums annual `base_salary` across selected active employees. |
| `Total Compensation` | Sums `base_salary + bonus` across selected active employees. |
| `Total Bonus Pool` | Sums annual `bonus` payouts for selected employees. |
| `Avg Base Salary` | Computes mean annual `base_salary` matching SQL `AVG(base_salary)`. |
| `Median Base Salary` | Computes the 50th-percentile `base_salary` to mitigate executive skew. |
| `Avg Total Compensation` | Computes mean annual total compensation (`base_salary + bonus`). |
| `Min Base Salary` / `Max Base Salary` | Returns lowest and highest `base_salary` within the active slice. |
| `Salary Spread` | Measures internal pay range (`Max Base Salary - Min Base Salary`). |
| `Dept Avg Salary Rank` | Ranks visible departments descending by `Avg Base Salary` with gaps (`SKIP`). |
| `Dept Avg Salary Dense Rank` | Ranks visible departments descending by `Avg Base Salary` without gaps (`DENSE`). |
| `Employee Salary Rank in Dept` | Ranks employees within their department by salary using `RANK()` semantics (`SKIP`). |
| `Employee Salary Dense Rank in Dept` | Ranks employees within their department into contiguous salary tiers (`DENSE`). |
| `Headcount % of Selected Scope` | Calculates share of total filtered headcount belonging to each salary band. |
| `Band Headcount % Within Department` | Calculates each salary band's share inside a single department (sums to 100%). |
| `Monthly Hires` | Counts validated hires occurring in the selected calendar month. |
| `Cumulative Hires` | Computes running total headcount across `dim_date` up to the current month. |
| `Prev Month Hires` / `MoM Hires Variance` | Compares current month hires against the prior month (`DATEADD(-1, MONTH)`). |
| `Avg New Hire Base Salary` | Computes average starting base salary for employees hired in the selected period. |
| `Bonus % of Base Payroll` | Computes ratio of total annual bonus pool to total base payroll using safe `DIVIDE`. |
| `Tie Divergence Rows` | Counts active employees whose positional `RANK` differs from contiguous `DENSE_RANK`. |

---

## 6. Visual Mapping, Drill-Through Page & Color Formatting Tips (P13)

### Visual Type per Business Question
| Business Question | Report Page | Recommended Visual Type |
|---|---|---|
| Q1: Department average salaries & rank | Page 1 (Overview) | Clustered Horizontal Bar Chart + Department KPI Matrix |
| Q2: Tied salaries (`RANK` vs `DENSE_RANK`) | Page 2 (Salary Bands & Ties) | Matrix / Table with conditional tie highlighting + Scatter/Dot plot |
| Q3: Salary band mix per department | Page 2 (Salary Bands & Ties) | 100% Stacked Bar Chart + Clustered Column Chart |
| Q4: Monthly hiring trends & MoM delta | Page 3 (Hiring Trends & DQ) | Line and Clustered Column Combo Chart + Multi-Series Line Chart |
| Q5: Data-quality & quarantine impact | Page 3 (Hiring Trends & DQ) | Multi-row KPI Card + Quarantine Audit Table (`data_quality_quarantine.csv`) |

### Drill-Through Page Setup (Page 4: *Employee & Department Detail*)
1. Create a hidden detail page named **Department & Employee Detail**.
2. Drag `dim_department[department_name]` and `dim_salary_band[salary_band_label]` into the **Drill-through** fields well.
3. Add a **Back** button (`Insert -> Buttons -> Back`) and a detailed employee table showing `employee_id`, `full_name`, `job_title`, `job_level`, `hire_date`, `base_salary`, `[Employee Salary Rank in Dept]`, and `[Employee Salary Dense Rank in Dept]`.
4. Users can right-click any department bar on Page 1 or salary-band segment on Page 2 -> **Drill through -> Department & Employee Detail**.

### Formatting Tips for Readable, Accessible Colors
- **Use a Colorblind-Safe Categorical Palette:** Pair Deep Navy (`#1E3A8A`), Cerulean Blue (`#2563EB`), Teal (`#0D9488`), Amber (`#D97706`), and Rose (`#E11D48`) — avoid red/green pairs for categorical series.
- **Maintain Strong Contrast (`>= 4.5:1`):** Use dark slate text (`#0F172A`) on light neutral card backgrounds (`#F8FAFC` / `#FFFFFF`), never light gray text on colored bars.
- **Limit Colors per Page:** Reserve bright accent colors for the top-performing or flagged category (e.g., `RANK != DENSE_RANK` tie highlight in soft amber), and keep gridlines subtle (`#E2E8F0`, dashed).
- **Consistent Alignment & Whitespace:** Align slicers cleanly in a left or top ribbon (`16px` padding between cards) and format all currency tooltips to `$#,##0`.
