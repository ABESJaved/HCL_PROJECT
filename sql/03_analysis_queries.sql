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
-- Query 5: Monthly Hiring Trend (Overall + Cumulative Hires)
-- -----------------------------------------------------------------------------
SELECT
    TO_CHAR(TRUNC(f.hire_date, 'MM'), 'YYYY-MM')       AS hire_month,
    COUNT(*)                                           AS monthly_hires,
    SUM(COUNT(*)) OVER (ORDER BY TRUNC(f.hire_date, 'MM')) AS cumulative_hires,
    ROUND(AVG(f.base_salary), 2)                       AS avg_new_hire_salary
FROM fact_employee_compensation f
GROUP BY TRUNC(f.hire_date, 'MM')
ORDER BY TRUNC(f.hire_date, 'MM');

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
