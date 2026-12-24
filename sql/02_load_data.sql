-- =============================================================================
-- 02_load_data.sql
-- Target RDBMS : Oracle Database 19c / 21c / 23ai
-- Purpose      : Seed reference dimensions and load fact_employee_compensation
--                from stg_hr_salaries_raw with SQL-side deduplication and
--                future-hire-date quarantine guards.
-- =============================================================================

-- Reference cutoff date matching Python pipeline (2026-12-15)
DEFINE AS_OF_DATE = '2026-12-15'

-- -----------------------------------------------------------------------------
-- 1. Seed / Merge dim_department
-- -----------------------------------------------------------------------------
MERGE INTO dim_department tgt
USING (
    SELECT 1 AS department_key, 'DEPT-101' AS department_code, 'Academic Instruction'   AS department_name, 'Academic'       AS department_group FROM dual UNION ALL
    SELECT 2, 'DEPT-102', 'Educational Technology', 'Technology'     FROM dual UNION ALL
    SELECT 3, 'DEPT-103', 'Institutional Research', 'Analytics'      FROM dual UNION ALL
    SELECT 4, 'DEPT-104', 'Student Services',       'Operations'     FROM dual UNION ALL
    SELECT 5, 'DEPT-105', 'Finance & Grants',       'Administration' FROM dual UNION ALL
    SELECT 6, 'DEPT-106', 'Human Resources',        'Administration' FROM dual
) src
ON (tgt.department_key = src.department_key)
WHEN MATCHED THEN
    UPDATE SET tgt.department_code  = src.department_code,
               tgt.department_name  = src.department_name,
               tgt.department_group = src.department_group
WHEN NOT MATCHED THEN
    INSERT (department_key, department_code, department_name, department_group)
    VALUES (src.department_key, src.department_code, src.department_name, src.department_group);

-- -----------------------------------------------------------------------------
-- 2. Seed / Merge dim_salary_band
-- -----------------------------------------------------------------------------
MERGE INTO dim_salary_band tgt
USING (
    SELECT 1 AS salary_band_key, 'Band 1: < $60k'         AS salary_band_label,      0 AS min_salary,  59999 AS max_salary, 1 AS band_sort_order FROM dual UNION ALL
    SELECT 2, 'Band 2: $60k - $84.9k',   60000,  84999, 2 FROM dual UNION ALL
    SELECT 3, 'Band 3: $85k - $109.9k',  85000, 109999, 3 FROM dual UNION ALL
    SELECT 4, 'Band 4: $110k - $134.9k',110000, 134999, 4 FROM dual UNION ALL
    SELECT 5, 'Band 5: >= $135k',       135000,   NULL, 5 FROM dual
) src
ON (tgt.salary_band_key = src.salary_band_key)
WHEN MATCHED THEN
    UPDATE SET tgt.salary_band_label = src.salary_band_label,
               tgt.min_salary        = src.min_salary,
               tgt.max_salary        = src.max_salary,
               tgt.band_sort_order   = src.band_sort_order
WHEN NOT MATCHED THEN
    INSERT (salary_band_key, salary_band_label, min_salary, max_salary, band_sort_order)
    VALUES (src.salary_band_key, src.salary_band_label, src.min_salary, src.max_salary, src.band_sort_order);

-- -----------------------------------------------------------------------------
-- 3. Populate dim_date for all valid staged hire dates
-- -----------------------------------------------------------------------------
MERGE INTO dim_date tgt
USING (
    SELECT DISTINCT
        TO_NUMBER(TO_CHAR(hire_date, 'YYYYMMDD'))   AS date_key,
        TRUNC(hire_date)                            AS full_date,
        EXTRACT(YEAR FROM hire_date)                AS year_num,
        TO_NUMBER(TO_CHAR(hire_date, 'Q'))          AS quarter_num,
        TO_CHAR(hire_date, 'YYYY') || '-Q' || TO_CHAR(hire_date, 'Q') AS quarter_label,
        EXTRACT(MONTH FROM hire_date)               AS month_num,
        TRIM(TO_CHAR(hire_date, 'Month'))           AS month_name,
        TO_CHAR(hire_date, 'Mon')                   AS month_short,
        TO_CHAR(hire_date, 'YYYY-MM')               AS year_month
    FROM stg_hr_salaries_raw
    WHERE hire_date <= TO_DATE('&AS_OF_DATE', 'YYYY-MM-DD')
      AND base_salary > 0
      AND bonus >= 0
) src
ON (tgt.date_key = src.date_key)
WHEN NOT MATCHED THEN
    INSERT (date_key, full_date, year_num, quarter_num, quarter_label, month_num, month_name, month_short, year_month)
    VALUES (src.date_key, src.full_date, src.year_num, src.quarter_num, src.quarter_label, src.month_num, src.month_name, src.month_short, src.year_month);

-- -----------------------------------------------------------------------------
-- 4. Quarantine duplicate and future-hire rows from staging before fact load
--    Uses canonical CASE department normalization and avoids duplicate audit rows
--    on rerun for the same (employee_id, record_updated_at, issue_code).
-- -----------------------------------------------------------------------------
INSERT INTO dq_quarantine_audit (
    employee_id, department_name, hire_date, base_salary, record_updated_at, issue_code, resolution_note
)
SELECT
    q.employee_id,
    q.department_name,
    q.hire_date,
    q.base_salary,
    q.record_updated_at,
    q.issue_code,
    q.resolution_note
FROM (
    SELECT
        UPPER(TRIM(employee_id)) AS employee_id,
        CASE LOWER(REGEXP_REPLACE(TRIM(department_name), '\s+', ' '))
            WHEN 'academic instruction'   THEN 'Academic Instruction'
            WHEN 'educational technology' THEN 'Educational Technology'
            WHEN 'institutional research' THEN 'Institutional Research'
            WHEN 'student services'       THEN 'Student Services'
            WHEN 'finance & grants'       THEN 'Finance & Grants'
            WHEN 'human resources'        THEN 'Human Resources'
            ELSE INITCAP(REGEXP_REPLACE(TRIM(department_name), '\s+', ' '))
        END AS department_name,
        hire_date,
        base_salary,
        record_updated_at,
        CASE
            WHEN rn > 1 AND is_exact_dup = 1 THEN 'EXACT_DUPLICATE_EMPLOYEE_ID'
            WHEN rn > 1 THEN 'CONFLICTING_DUPLICATE_EMPLOYEE_ID'
            WHEN hire_date > TO_DATE('&AS_OF_DATE', 'YYYY-MM-DD') THEN 'FUTURE_HIRE_DATE'
            ELSE 'INVALID_COMPENSATION'
        END AS issue_code,
        CASE
            WHEN rn > 1 AND is_exact_dup = 1 THEN 'Exact duplicate employee_id row filtered by ROW_NUMBER() window.'
            WHEN rn > 1 THEN 'Superseded by newer record_updated_at (tie-break base_salary DESC).'
            WHEN hire_date > TO_DATE('&AS_OF_DATE', 'YYYY-MM-DD') THEN 'hire_date exceeds as_of_date &AS_OF_DATE.'
            ELSE 'base_salary <= 0 or bonus < 0.'
        END AS resolution_note,
        rn
    FROM (
        SELECT
            s.*,
            ROW_NUMBER() OVER (
                PARTITION BY UPPER(TRIM(s.employee_id))
                ORDER BY s.record_updated_at DESC, s.base_salary DESC
            ) AS rn,
            CASE
                WHEN COUNT(*) OVER (
                    PARTITION BY
                        UPPER(TRIM(s.employee_id)),
                        REGEXP_REPLACE(TRIM(s.full_name), '\s+', ' '),
                        LOWER(REGEXP_REPLACE(TRIM(s.department_name), '\s+', ' ')),
                        REGEXP_REPLACE(TRIM(s.job_title), '\s+', ' '),
                        TRIM(s.job_level),
                        NVL(NULLIF(TRIM(s.education_level), ''), 'Unspecified'),
                        TRIM(s.employment_type),
                        TRIM(s.location),
                        TRUNC(s.hire_date),
                        s.base_salary,
                        s.bonus,
                        s.record_updated_at
                ) > 1 THEN 1
                ELSE 0
            END AS is_exact_dup
        FROM stg_hr_salaries_raw s
    )
    WHERE rn > 1
       OR hire_date > TO_DATE('&AS_OF_DATE', 'YYYY-MM-DD')
       OR base_salary <= 0
       OR bonus < 0
) q
WHERE NOT EXISTS (
    SELECT 1
    FROM dq_quarantine_audit a
    WHERE a.employee_id = q.employee_id
      AND a.record_updated_at = q.record_updated_at
      AND a.issue_code = q.issue_code
      AND a.base_salary = q.base_salary
);

-- -----------------------------------------------------------------------------
-- 5. Merge deduplicated, validated records into fact_employee_compensation
-- -----------------------------------------------------------------------------
MERGE INTO fact_employee_compensation tgt
USING (
    WITH ranked_stg AS (
        SELECT
            UPPER(TRIM(s.employee_id))                                    AS employee_id,
            REGEXP_REPLACE(TRIM(s.full_name), '\s+', ' ')                 AS full_name,
            CASE LOWER(REGEXP_REPLACE(TRIM(s.department_name), '\s+', ' '))
                WHEN 'academic instruction'   THEN 'Academic Instruction'
                WHEN 'educational technology' THEN 'Educational Technology'
                WHEN 'institutional research' THEN 'Institutional Research'
                WHEN 'student services'       THEN 'Student Services'
                WHEN 'finance & grants'       THEN 'Finance & Grants'
                WHEN 'human resources'        THEN 'Human Resources'
                ELSE INITCAP(REGEXP_REPLACE(TRIM(s.department_name), '\s+', ' '))
            END                                                           AS department_name,
            REGEXP_REPLACE(TRIM(s.job_title), '\s+', ' ')                 AS job_title,
            TRIM(s.job_level)                                             AS job_level,
            NVL(NULLIF(TRIM(s.education_level), ''), 'Unspecified')       AS education_level,
            TRIM(s.employment_type)                                       AS employment_type,
            TRIM(s.location)                                              AS location,
            TRUNC(s.hire_date)                                            AS hire_date,
            TO_NUMBER(TO_CHAR(s.hire_date, 'YYYYMMDD'))                   AS hire_date_key,
            s.base_salary,
            s.bonus,
            (s.base_salary + s.bonus)                                     AS total_compensation,
            ROW_NUMBER() OVER (
                PARTITION BY UPPER(TRIM(s.employee_id))
                ORDER BY s.record_updated_at DESC, s.base_salary DESC
            ) AS rn
        FROM stg_hr_salaries_raw s
    )
    SELECT
        r.employee_id,
        r.full_name,
        d.department_key,
        sb.salary_band_key,
        r.hire_date_key,
        r.hire_date,
        r.job_title,
        r.job_level,
        r.education_level,
        r.employment_type,
        r.location,
        r.base_salary,
        r.bonus,
        r.total_compensation
    FROM ranked_stg r
    JOIN dim_department d
      ON d.department_name = r.department_name
    JOIN dim_salary_band sb
      ON r.base_salary >= sb.min_salary
     AND (sb.max_salary IS NULL OR r.base_salary <= sb.max_salary)
    WHERE r.rn = 1
      AND r.hire_date <= TO_DATE('&AS_OF_DATE', 'YYYY-MM-DD')
      AND r.base_salary > 0
      AND r.bonus >= 0
) src
ON (tgt.employee_id = src.employee_id)
WHEN MATCHED THEN
    UPDATE SET
        tgt.full_name          = src.full_name,
        tgt.department_key     = src.department_key,
        tgt.salary_band_key    = src.salary_band_key,
        tgt.hire_date_key      = src.hire_date_key,
        tgt.hire_date          = src.hire_date,
        tgt.job_title          = src.job_title,
        tgt.job_level          = src.job_level,
        tgt.education_level    = src.education_level,
        tgt.employment_type    = src.employment_type,
        tgt.location           = src.location,
        tgt.base_salary        = src.base_salary,
        tgt.bonus              = src.bonus,
        tgt.total_compensation = src.total_compensation
WHEN NOT MATCHED THEN
    INSERT (
        employee_id, full_name, department_key, salary_band_key, hire_date_key,
        hire_date, job_title, job_level, education_level, employment_type,
        location, base_salary, bonus, total_compensation
    )
    VALUES (
        src.employee_id, src.full_name, src.department_key, src.salary_band_key, src.hire_date_key,
        src.hire_date, src.job_title, src.job_level, src.education_level, src.employment_type,
        src.location, src.base_salary, src.bonus, src.total_compensation
    );

COMMIT;
