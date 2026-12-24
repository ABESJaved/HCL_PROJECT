-- =============================================================================
-- 04_reporting_views.sql
-- Target RDBMS : Oracle Database 19c / 21c / 23ai
-- Purpose      : Semantic reporting views consumed by Power BI
-- =============================================================================

-- 1. Department Salary Summary View
CREATE OR REPLACE VIEW vw_dept_salary_summary AS
SELECT
    d.department_key,
    d.department_code,
    d.department_name,
    d.department_group,
    COUNT(f.employee_key)                                    AS headcount,
    ROUND(AVG(f.base_salary), 2)                             AS avg_base_salary,
    MIN(f.base_salary)                                       AS min_base_salary,
    MAX(f.base_salary)                                       AS max_base_salary,
    SUM(f.base_salary)                                       AS total_base_payroll,
    ROUND(AVG(f.total_compensation), 2)                      AS avg_total_compensation,
    RANK()       OVER (ORDER BY AVG(f.base_salary) DESC)     AS dept_avg_salary_rank,
    DENSE_RANK() OVER (ORDER BY AVG(f.base_salary) DESC)     AS dept_avg_salary_dense_rank
FROM dim_department d
JOIN fact_employee_compensation f
  ON d.department_key = f.department_key
GROUP BY
    d.department_key,
    d.department_code,
    d.department_name,
    d.department_group;

-- 2. Employee Salary Ranking View (RANK & DENSE_RANK within Department)
CREATE OR REPLACE VIEW vw_employee_salary_ranks AS
SELECT
    f.employee_key,
    f.employee_id,
    f.full_name,
    d.department_key,
    d.department_name,
    d.department_group,
    f.job_title,
    f.job_level,
    f.education_level,
    f.employment_type,
    f.location,
    f.hire_date,
    TO_CHAR(f.hire_date, 'YYYY-MM')                          AS hire_year_month,
    sb.salary_band_key,
    sb.salary_band_label,
    sb.band_sort_order,
    f.base_salary,
    f.bonus,
    f.total_compensation,
    RANK()       OVER (PARTITION BY d.department_name ORDER BY f.base_salary DESC) AS dept_salary_rank,
    DENSE_RANK() OVER (PARTITION BY d.department_name ORDER BY f.base_salary DESC) AS dept_salary_dense_rank,
    COUNT(*)     OVER (PARTITION BY d.department_name, f.base_salary)              AS dept_salary_tie_count,
    ROUND(AVG(f.base_salary) OVER (PARTITION BY d.department_name), 2)             AS dept_avg_salary
FROM fact_employee_compensation f
JOIN dim_department d
  ON f.department_key = d.department_key
JOIN dim_salary_band sb
  ON f.salary_band_key = sb.salary_band_key;

-- 3. Monthly Hiring Trends View (Department x Month Grain)
CREATE OR REPLACE VIEW vw_monthly_hiring_trends AS
SELECT
    dt.year_num,
    dt.quarter_label,
    dt.month_num,
    dt.month_short,
    dt.year_month                                            AS hire_month,
    d.department_key,
    d.department_name,
    d.department_group,
    COUNT(f.employee_key)                                    AS monthly_hires,
    ROUND(AVG(f.base_salary), 2)                             AS avg_hire_salary,
    SUM(f.base_salary)                                       AS new_hire_payroll
FROM fact_employee_compensation f
JOIN dim_department d
  ON f.department_key = d.department_key
JOIN dim_date dt
  ON f.hire_date_key = dt.date_key
GROUP BY
    dt.year_num,
    dt.quarter_label,
    dt.month_num,
    dt.month_short,
    dt.year_month,
    d.department_key,
    d.department_name,
    d.department_group;

-- 4. Salary Band Distribution View
CREATE OR REPLACE VIEW vw_salary_band_distribution AS
SELECT
    d.department_key,
    d.department_name,
    sb.salary_band_key,
    sb.salary_band_label,
    sb.band_sort_order,
    COUNT(f.employee_key)                                    AS employee_count,
    ROUND(AVG(f.base_salary), 2)                             AS avg_band_salary,
    SUM(f.base_salary)                                       AS band_total_payroll
FROM fact_employee_compensation f
JOIN dim_department d
  ON f.department_key = d.department_key
JOIN dim_salary_band sb
  ON f.salary_band_key = sb.salary_band_key
GROUP BY
    d.department_key,
    d.department_name,
    sb.salary_band_key,
    sb.salary_band_label,
    sb.band_sort_order;

-- 5. Education & Employment Mix View
CREATE OR REPLACE VIEW vw_education_employment_mix AS
SELECT
    f.education_level,
    f.employment_type,
    COUNT(*)                            AS headcount,
    ROUND(AVG(f.base_salary), 2)        AS avg_base_salary,
    ROUND(AVG(f.total_compensation), 2) AS avg_total_comp
FROM fact_employee_compensation f
GROUP BY
    f.education_level,
    f.employment_type;

-- 6. Data-Quality Quarantine Summary View
CREATE OR REPLACE VIEW vw_data_quality_summary AS
SELECT
    issue_code,
    COUNT(*)                            AS quarantined_rows,
    SUM(NVL(base_salary, 0))            AS total_quarantined_base_salary,
    MIN(hire_date)                      AS min_hire_date,
    MAX(hire_date)                      AS max_hire_date
FROM dq_quarantine_audit
GROUP BY issue_code;
