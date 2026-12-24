-- =============================================================================
-- queries_sqlite.sql
-- 10 Business-Question Analytical Queries (SQLite 3.25+ Window Functions)
-- Covers: JOIN, GROUP BY, CASE, RANK(), DENSE_RANK(), and LAG()
-- Note: Each query block below starts with a CSV target marker so
--       scripts/run_sqlite_pipeline.py saves each result to reports/sql_outputs/.
-- =============================================================================

-- QUERY: q1_department_salary_rankings.csv
-- Q1: How do departments rank by average base salary (RANK vs DENSE_RANK) and headcount?
-- Oracle diff: Replace IF/standard SQLite syntax if needed; Oracle also supports MEDIAN(f.base_salary).
SELECT
    d.department_code,
    d.department_name,
    d.department_group,
    COUNT(*)                                             AS headcount,
    ROUND(AVG(f.base_salary), 2)                         AS avg_base_salary,
    MIN(f.base_salary)                                   AS min_base_salary,
    MAX(f.base_salary)                                   AS max_base_salary,
    SUM(f.base_salary)                                   AS total_base_payroll,
    ROUND(AVG(f.total_compensation), 2)                  AS avg_total_compensation,
    RANK()       OVER (ORDER BY AVG(f.base_salary) DESC) AS dept_salary_rank,
    DENSE_RANK() OVER (ORDER BY AVG(f.base_salary) DESC) AS dept_salary_dense_rank
FROM fact_employee_compensation f
JOIN dim_department d
  ON f.department_key = d.department_key
GROUP BY d.department_code, d.department_name, d.department_group
ORDER BY avg_base_salary DESC, d.department_name;

-- QUERY: q2_employee_ranks_and_ties.csv
-- Q2: Within each department, how do employees rank on base salary when ties occur?
-- Oracle diff: Identical ANSI window syntax; in Oracle also usable inside CREATE OR REPLACE VIEW.
SELECT
    d.department_name,
    f.employee_id,
    f.full_name,
    f.job_title,
    f.job_level,
    f.base_salary,
    sb.salary_band_label,
    RANK()       OVER (PARTITION BY d.department_name ORDER BY f.base_salary DESC) AS salary_rank,
    DENSE_RANK() OVER (PARTITION BY d.department_name ORDER BY f.base_salary DESC) AS salary_dense_rank,
    COUNT(*)     OVER (PARTITION BY d.department_name, f.base_salary)              AS tie_group_size
FROM fact_employee_compensation f
JOIN dim_department d
  ON f.department_key = d.department_key
JOIN dim_salary_band sb
  ON f.salary_band_key = sb.salary_band_key
ORDER BY d.department_name, salary_rank, f.employee_id;

-- QUERY: q3_salary_band_distribution.csv
-- Q3: What is the salary band headcount and share (%) within each department?
-- Oracle diff: Multiply by 100.0 in SQLite to force float division (Oracle NUMBER divides as float).
SELECT
    d.department_name,
    sb.band_sort_order,
    sb.salary_band_label,
    COUNT(f.employee_key) AS headcount,
    ROUND(
        100.0 * COUNT(f.employee_key) / SUM(COUNT(f.employee_key)) OVER (PARTITION BY d.department_name),
        2
    ) AS pct_of_department,
    ROUND(AVG(f.base_salary), 2) AS avg_band_salary
FROM fact_employee_compensation f
JOIN dim_department d
  ON f.department_key = d.department_key
JOIN dim_salary_band sb
  ON f.salary_band_key = sb.salary_band_key
GROUP BY d.department_name, sb.band_sort_order, sb.salary_band_label
ORDER BY d.department_name, sb.band_sort_order;

-- QUERY: q4_monthly_hiring_mom_lag.csv
-- Q4: How do monthly hires trend over time with continuous-month MoM (LAG) changes?
-- Note: Generates a continuous month spine (min..max hire month) so zero-hire months
--       such as 2026-09 are preserved and LAG() compares strictly consecutive months.
-- Oracle diff: Replace WITH RECURSIVE spine with CONNECT BY LEVEL or a pre-populated calendar dim.
WITH RECURSIVE bounds AS (
    SELECT
        MIN(dt.year_month) AS min_ym,
        MAX(dt.year_month) AS max_ym
    FROM fact_employee_compensation f
    JOIN dim_date dt
      ON f.hire_date_key = dt.date_key
),
month_spine(hire_month) AS (
    SELECT min_ym || '-01' FROM bounds
    UNION ALL
    SELECT date(hire_month, '+1 month')
    FROM month_spine, bounds
    WHERE strftime('%Y-%m', date(hire_month, '+1 month')) <= bounds.max_ym
),
actual_monthly AS (
    SELECT
        dt.year_month AS hire_month,
        COUNT(*) AS monthly_hires,
        ROUND(AVG(f.base_salary), 2) AS avg_hire_salary
    FROM fact_employee_compensation f
    JOIN dim_date dt
      ON f.hire_date_key = dt.date_key
    GROUP BY dt.year_month
),
monthly AS (
    SELECT
        strftime('%Y-%m', ms.hire_month) AS hire_month,
        COALESCE(am.monthly_hires, 0) AS monthly_hires,
        am.avg_hire_salary
    FROM month_spine ms
    LEFT JOIN actual_monthly am
      ON strftime('%Y-%m', ms.hire_month) = am.hire_month
)
SELECT
    hire_month,
    monthly_hires,
    LAG(monthly_hires, 1, 0) OVER (ORDER BY hire_month) AS prev_month_hires,
    monthly_hires - LAG(monthly_hires, 1, 0) OVER (ORDER BY hire_month) AS mom_hire_delta,
    SUM(monthly_hires) OVER (ORDER BY hire_month) AS cumulative_hires,
    COALESCE(avg_hire_salary, 0.0) AS avg_hire_salary
FROM monthly
ORDER BY hire_month;

-- QUERY: q5_pay_tier_case_breakdown.csv
-- Q5: Using CASE bucketing, how does each department split across Entry/Mid/Senior/Executive tiers and avg bonus?
-- Oracle diff: Identical ANSI CASE expression; Oracle supports NVL() alongside COALESCE().
SELECT
    d.department_name,
    CASE
        WHEN f.base_salary < 65000 THEN 'Tier 1: Entry (<$65k)'
        WHEN f.base_salary < 95000 THEN 'Tier 2: Mid ($65k-$94.9k)'
        WHEN f.base_salary < 130000 THEN 'Tier 3: Senior ($95k-$129.9k)'
        ELSE 'Tier 4: Executive (>=$130k)'
    END AS compensation_tier,
    COUNT(*) AS headcount,
    ROUND(AVG(f.base_salary), 2) AS avg_base_salary,
    ROUND(AVG(f.bonus), 2) AS avg_bonus
FROM fact_employee_compensation f
JOIN dim_department d
  ON f.department_key = d.department_key
GROUP BY d.department_name, compensation_tier
ORDER BY d.department_name, MIN(f.base_salary);

-- QUERY: q6_education_and_employment_mix.csv
-- Q6: How do average salaries compare across Education Level and Employment Type?
-- Oracle diff: Identical GROUP BY; Oracle supports ROLLUP/CUBE for subtotals.
SELECT
    f.education_level,
    f.employment_type,
    COUNT(*) AS headcount,
    ROUND(AVG(f.base_salary), 2) AS avg_base_salary,
    ROUND(AVG(f.total_compensation), 2) AS avg_total_comp
FROM fact_employee_compensation f
GROUP BY f.education_level, f.employment_type
ORDER BY avg_base_salary DESC, headcount DESC;

-- QUERY: q7_hiring_by_dept_and_year.csv
-- Q7: Which departments drove hiring growth across 2024, 2025, and 2026?
-- Oracle uses CONNECT BY for the year spine; both preserve zero-hire department-years.
WITH RECURSIVE year_bounds AS (
    SELECT MIN(year_num) AS min_year, MAX(year_num) AS max_year
    FROM dim_date
),
years(hire_year) AS (
    SELECT min_year FROM year_bounds
    UNION ALL
    SELECT hire_year + 1
    FROM years, year_bounds
    WHERE hire_year < max_year
),
dept_yr AS (
    SELECT
        d.department_name,
        y.hire_year,
        COUNT(f.employee_key) AS hires,
        ROUND(AVG(f.base_salary), 2) AS avg_hire_salary
    FROM dim_department d
    CROSS JOIN years y
    LEFT JOIN dim_date dt
      ON dt.year_num = y.hire_year
    LEFT JOIN fact_employee_compensation f
      ON f.department_key = d.department_key
     AND f.hire_date_key = dt.date_key
    GROUP BY d.department_name, y.hire_year
)
SELECT
    department_name,
    hire_year,
    hires,
    COALESCE(LAG(hires) OVER (PARTITION BY department_name ORDER BY hire_year), 0) AS prev_year_hires,
    hires - COALESCE(LAG(hires) OVER (PARTITION BY department_name ORDER BY hire_year), 0) AS yoy_hire_change,
    avg_hire_salary
FROM dept_yr
ORDER BY department_name, hire_year;

-- QUERY: q8_location_salary_summary.csv
-- Q8: How do headcount, base salary, and bonus compare across campuses and Remote work?
SELECT
    f.location,
    COUNT(*) AS headcount,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS pct_of_workforce,
    ROUND(AVG(f.base_salary), 2) AS avg_base_salary,
    MIN(f.base_salary) AS min_base_salary,
    MAX(f.base_salary) AS max_base_salary,
    ROUND(AVG(f.bonus), 2) AS avg_bonus,
    ROUND(100.0 * SUM(f.bonus) / SUM(f.base_salary), 2) AS bonus_pct_of_base
FROM fact_employee_compensation f
GROUP BY f.location
ORDER BY avg_base_salary DESC, f.location;

-- QUERY: q9_job_level_progression.csv
-- Q9: What is the salary progression from Junior to Director within each department?
SELECT
    d.department_name,
    f.job_level,
    CASE f.job_level
        WHEN 'Junior' THEN 1
        WHEN 'Mid' THEN 2
        WHEN 'Senior' THEN 3
        WHEN 'Lead' THEN 4
        WHEN 'Director' THEN 5
        ELSE 99
    END AS level_order,
    COUNT(*) AS headcount,
    ROUND(AVG(f.base_salary), 2) AS avg_base_salary,
    MIN(f.base_salary) AS min_base_salary,
    MAX(f.base_salary) AS max_base_salary,
    ROUND(AVG(f.total_compensation), 2) AS avg_total_comp
FROM fact_employee_compensation f
JOIN dim_department d
  ON f.department_key = d.department_key
GROUP BY d.department_name, f.job_level, level_order
ORDER BY d.department_name, level_order;

-- QUERY: q10_bonus_compensation_ratio.csv
-- Q10: How does bonus payout share (% of base salary) vary by department and job level?
SELECT
    d.department_name,
    f.job_level,
    COUNT(*) AS headcount,
    SUM(f.base_salary) AS total_base_payroll,
    SUM(f.bonus) AS total_bonus_pool,
    ROUND(100.0 * SUM(f.bonus) / SUM(f.base_salary), 2) AS bonus_pct_of_base,
    ROUND(AVG(f.total_compensation), 2) AS avg_total_comp
FROM fact_employee_compensation f
JOIN dim_department d
  ON f.department_key = d.department_key
GROUP BY d.department_name, f.job_level
ORDER BY bonus_pct_of_base DESC, d.department_name, f.job_level;
