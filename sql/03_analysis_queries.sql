-- =============================================================================
-- 03_analysis_queries.sql
-- Target RDBMS : Oracle Database 19c / 21c / 23ai
-- Purpose      : Core analytical SQL queries for department averages,
--                RANK vs DENSE_RANK salary ties, salary bands, and monthly hiring
-- =============================================================================

-- -----------------------------------------------------------------------------
-- Query 1: Department Salary Summary + Department Rank by Average Salary
-- -----------------------------------------------------------------------------
SELECT
    d.department_code,
    d.department_name,
    d.department_group,
    COUNT(*)                                        AS headcount,
    ROUND(AVG(f.base_salary), 2)                    AS avg_base_salary,
    ROUND(MEDIAN(f.base_salary), 2)                 AS median_base_salary,
    MIN(f.base_salary)                              AS min_base_salary,
    MAX(f.base_salary)                              AS max_base_salary,
    SUM(f.base_salary)                              AS total_base_payroll,
    ROUND(AVG(f.total_compensation), 2)             AS avg_total_comp,
    RANK()       OVER (ORDER BY AVG(f.base_salary) DESC) AS dept_salary_rank,
    DENSE_RANK() OVER (ORDER BY AVG(f.base_salary) DESC) AS dept_salary_dense_rank
FROM fact_employee_compensation f
JOIN dim_department d
  ON f.department_key = d.department_key
GROUP BY
    d.department_code,
    d.department_name,
    d.department_group
ORDER BY
    avg_base_salary DESC,
    d.department_name;

-- -----------------------------------------------------------------------------
-- Query 2: Employee Salary Ranking Within Each Department (RANK vs DENSE_RANK)
-- Demonstrates gap (RANK) vs gapless (DENSE_RANK) behavior on tied salaries.
-- -----------------------------------------------------------------------------
WITH emp_ranks AS (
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
        COUNT(*)     OVER (PARTITION BY d.department_name, f.base_salary)              AS tie_group_size,
        ROUND(AVG(f.base_salary) OVER (PARTITION BY d.department_name), 2)             AS dept_avg_salary
    FROM fact_employee_compensation f
    JOIN dim_department d
      ON f.department_key = d.department_key
    JOIN dim_salary_band sb
      ON f.salary_band_key = sb.salary_band_key
)
SELECT
    department_name,
    employee_id,
    full_name,
    job_title,
    base_salary,
    salary_band_label,
    salary_rank,
    salary_dense_rank,
    tie_group_size,
    dept_avg_salary,
    ROUND(base_salary - dept_avg_salary, 2) AS variance_from_dept_avg
FROM emp_ranks
ORDER BY
    department_name,
    salary_rank,
    employee_id;

-- -----------------------------------------------------------------------------
-- Query 3: Tied Salary Audit Query (Explicitly inspect where RANK != DENSE_RANK)
-- -----------------------------------------------------------------------------
WITH emp_ranks AS (
    SELECT
        d.department_name,
        f.employee_id,
        f.full_name,
        f.base_salary,
        RANK()       OVER (PARTITION BY d.department_name ORDER BY f.base_salary DESC) AS salary_rank,
        DENSE_RANK() OVER (PARTITION BY d.department_name ORDER BY f.base_salary DESC) AS salary_dense_rank,
        COUNT(*)     OVER (PARTITION BY d.department_name, f.base_salary)              AS tie_count
    FROM fact_employee_compensation f
    JOIN dim_department d
      ON f.department_key = d.department_key
)
SELECT
    department_name,
    employee_id,
    full_name,
    base_salary,
    salary_rank,
    salary_dense_rank,
    tie_count
FROM emp_ranks
WHERE tie_count > 1
   OR salary_rank <> salary_dense_rank
ORDER BY
    department_name,
    salary_rank,
    employee_id;

-- -----------------------------------------------------------------------------
-- Query 4: Salary Band Distribution by Department
-- -----------------------------------------------------------------------------
SELECT
    d.department_name,
    sb.band_sort_order,
    sb.salary_band_label,
    COUNT(f.employee_key)                                                          AS employee_count,
    ROUND(100 * COUNT(f.employee_key) / SUM(COUNT(f.employee_key)) OVER (PARTITION BY d.department_name), 2) AS pct_of_department,
    ROUND(AVG(f.base_salary), 2)                                                   AS avg_band_salary
FROM fact_employee_compensation f
JOIN dim_department d
  ON f.department_key = d.department_key
JOIN dim_salary_band sb
  ON f.salary_band_key = sb.salary_band_key
GROUP BY
    d.department_name,
    sb.band_sort_order,
    sb.salary_band_label
ORDER BY
    d.department_name,
    sb.band_sort_order;

-- -----------------------------------------------------------------------------
-- Query 5: Monthly Hiring Trend (Continuous Month Spine + MoM LAG + Cumulative)
-- Ensures zero-hire months (e.g., 2026-09) are represented for accurate MoM LAG.
-- -----------------------------------------------------------------------------
WITH bounds AS (
    SELECT
        TRUNC(MIN(hire_date), 'MM') AS min_mm,
        TRUNC(MAX(hire_date), 'MM') AS max_mm
    FROM fact_employee_compensation
),
month_spine AS (
    SELECT ADD_MONTHS(min_mm, LEVEL - 1) AS month_start
    FROM bounds
    CONNECT BY ADD_MONTHS(min_mm, LEVEL - 1) <= max_mm
),
actual_monthly AS (
    SELECT
        TRUNC(f.hire_date, 'MM') AS month_start,
        COUNT(*)                 AS monthly_hires,
        ROUND(AVG(f.base_salary), 2) AS avg_new_hire_salary
    FROM fact_employee_compensation f
    GROUP BY TRUNC(f.hire_date, 'MM')
)
SELECT
    TO_CHAR(ms.month_start, 'YYYY-MM')                                    AS hire_month,
    NVL(am.monthly_hires, 0)                                              AS monthly_hires,
    LAG(NVL(am.monthly_hires, 0), 1, 0) OVER (ORDER BY ms.month_start)    AS prev_month_hires,
    NVL(am.monthly_hires, 0) - LAG(NVL(am.monthly_hires, 0), 1, 0)
        OVER (ORDER BY ms.month_start)                                    AS mom_hire_delta,
    SUM(NVL(am.monthly_hires, 0)) OVER (ORDER BY ms.month_start)          AS cumulative_hires,
    NVL(am.avg_new_hire_salary, 0)                                        AS avg_new_hire_salary
FROM month_spine ms
LEFT JOIN actual_monthly am
  ON ms.month_start = am.month_start
ORDER BY ms.month_start;

-- -----------------------------------------------------------------------------
-- Query 6: Monthly Hiring Trend by Department
-- -----------------------------------------------------------------------------
SELECT
    TO_CHAR(TRUNC(f.hire_date, 'MM'), 'YYYY-MM') AS hire_month,
    d.department_name,
    COUNT(*)                                     AS monthly_hires,
    ROUND(AVG(f.base_salary), 2)                 AS avg_hire_salary
FROM fact_employee_compensation f
JOIN dim_department d
  ON f.department_key = d.department_key
GROUP BY
    TRUNC(f.hire_date, 'MM'),
    d.department_name
ORDER BY
    hire_month,
    d.department_name;

-- -----------------------------------------------------------------------------
-- Query 7: Education Level & Employment Type Compensation Mix
-- -----------------------------------------------------------------------------
SELECT
    f.education_level,
    f.employment_type,
    COUNT(*)                            AS headcount,
    ROUND(AVG(f.base_salary), 2)        AS avg_base_salary,
    ROUND(AVG(f.total_compensation), 2) AS avg_total_comp
FROM fact_employee_compensation f
GROUP BY f.education_level, f.employment_type
ORDER BY avg_base_salary DESC, headcount DESC;

-- -----------------------------------------------------------------------------
-- Query 8: Year-over-Year Hiring Growth by Department (LAG)
-- -----------------------------------------------------------------------------
WITH year_bounds AS (
    SELECT MIN(year_num) AS min_year, MAX(year_num) AS max_year
    FROM dim_date
),
years AS (
    SELECT min_year + LEVEL - 1 AS hire_year
    FROM year_bounds
    CONNECT BY LEVEL <= max_year - min_year + 1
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
    NVL(LAG(hires) OVER (PARTITION BY department_name ORDER BY hire_year), 0) AS prev_year_hires,
    hires - NVL(LAG(hires) OVER (PARTITION BY department_name ORDER BY hire_year), 0) AS yoy_hire_change,
    avg_hire_salary
FROM dept_yr
ORDER BY department_name, hire_year;
