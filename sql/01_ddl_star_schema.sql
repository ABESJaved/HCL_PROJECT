-- =============================================================================
-- 01_ddl_star_schema.sql
-- Target RDBMS : Oracle Database 19c / 21c / 23ai
-- Purpose      : Star-schema DDL for Salary and Hiring Trends by Department
-- =============================================================================

-- Clean up existing objects (safe re-run)
BEGIN
    EXECUTE IMMEDIATE 'DROP VIEW vw_data_quality_summary';
EXCEPTION WHEN OTHERS THEN IF SQLCODE != -942 THEN RAISE; END IF;
END;
/
BEGIN
    EXECUTE IMMEDIATE 'DROP VIEW vw_education_employment_mix';
EXCEPTION WHEN OTHERS THEN IF SQLCODE != -942 THEN RAISE; END IF;
END;
/
BEGIN
    EXECUTE IMMEDIATE 'DROP VIEW vw_salary_band_distribution';
EXCEPTION WHEN OTHERS THEN IF SQLCODE != -942 THEN RAISE; END IF;
END;
/
BEGIN
    EXECUTE IMMEDIATE 'DROP VIEW vw_monthly_hiring_trends';
EXCEPTION WHEN OTHERS THEN IF SQLCODE != -942 THEN RAISE; END IF;
END;
/
BEGIN
    EXECUTE IMMEDIATE 'DROP VIEW vw_employee_salary_ranks';
EXCEPTION WHEN OTHERS THEN IF SQLCODE != -942 THEN RAISE; END IF;
END;
/
BEGIN
    EXECUTE IMMEDIATE 'DROP VIEW vw_dept_salary_summary';
EXCEPTION WHEN OTHERS THEN IF SQLCODE != -942 THEN RAISE; END IF;
END;
/

BEGIN
    FOR t IN (
        SELECT table_name FROM user_tables
        WHERE table_name IN (
            'FACT_EMPLOYEE_COMPENSATION',
            'DQ_QUARANTINE_AUDIT',
            'STG_HR_SALARIES_RAW',
            'DIM_DEPARTMENT',
            'DIM_SALARY_BAND',
            'DIM_DATE'
        )
    ) LOOP
        EXECUTE IMMEDIATE 'DROP TABLE ' || t.table_name || ' CASCADE CONSTRAINTS PURGE';
    END LOOP;
END;
/

-- -----------------------------------------------------------------------------
-- 1. Staging table for raw CSV ingestion
-- -----------------------------------------------------------------------------
CREATE TABLE stg_hr_salaries_raw (
    employee_id         VARCHAR2(20 CHAR)   NOT NULL,
    full_name           VARCHAR2(120 CHAR)  NOT NULL,
    department_name     VARCHAR2(100 CHAR)  NOT NULL,
    job_title           VARCHAR2(120 CHAR)  NOT NULL,
    job_level           VARCHAR2(30 CHAR)   NOT NULL,
    education_level     VARCHAR2(40 CHAR),
    employment_type     VARCHAR2(30 CHAR)   NOT NULL,
    location            VARCHAR2(60 CHAR)   NOT NULL,
    hire_date           DATE           NOT NULL,
    base_salary         NUMBER(12, 2)  NOT NULL,
    bonus               NUMBER(12, 2)  DEFAULT 0 NOT NULL,
    record_updated_at   TIMESTAMP      NOT NULL,
    ingested_at         TIMESTAMP      DEFAULT SYSTIMESTAMP NOT NULL
);

-- -----------------------------------------------------------------------------
-- 2. Dimension: Department
-- -----------------------------------------------------------------------------
CREATE TABLE dim_department (
    department_key      NUMBER(10)     NOT NULL,
    department_code     VARCHAR2(20 CHAR)   NOT NULL,
    department_name     VARCHAR2(100 CHAR)  NOT NULL,
    department_group    VARCHAR2(50 CHAR)   NOT NULL,
    CONSTRAINT pk_dim_department PRIMARY KEY (department_key),
    CONSTRAINT uq_dim_department_code UNIQUE (department_code),
    CONSTRAINT uq_dim_department_name UNIQUE (department_name)
);

-- -----------------------------------------------------------------------------
-- 3. Dimension: Salary Band
-- -----------------------------------------------------------------------------
CREATE TABLE dim_salary_band (
    salary_band_key     NUMBER(10)     NOT NULL,
    salary_band_label   VARCHAR2(50 CHAR)   NOT NULL,
    min_salary          NUMBER(12, 2)  NOT NULL,
    max_salary          NUMBER(12, 2),
    band_sort_order     NUMBER(4)      NOT NULL,
    CONSTRAINT pk_dim_salary_band PRIMARY KEY (salary_band_key),
    CONSTRAINT uq_dim_salary_band_label UNIQUE (salary_band_label),
    CONSTRAINT ck_salary_band_bounds CHECK (max_salary IS NULL OR max_salary >= min_salary)
);

-- -----------------------------------------------------------------------------
-- 4. Dimension: Date (Hire Date Grain)
-- -----------------------------------------------------------------------------
CREATE TABLE dim_date (
    date_key            NUMBER(8)      NOT NULL, -- YYYYMMDD
    full_date           DATE           NOT NULL,
    year_num            NUMBER(4)      NOT NULL,
    quarter_num         NUMBER(1)      NOT NULL,
    quarter_label       VARCHAR2(10 CHAR)   NOT NULL,
    month_num           NUMBER(2)      NOT NULL,
    month_name          VARCHAR2(15 CHAR)   NOT NULL,
    month_short         VARCHAR2(3 CHAR)    NOT NULL,
    year_month          CHAR(7)        NOT NULL, -- YYYY-MM
    CONSTRAINT pk_dim_date PRIMARY KEY (date_key),
    CONSTRAINT uq_dim_date_full UNIQUE (full_date),
    CONSTRAINT ck_dim_date_quarter CHECK (quarter_num BETWEEN 1 AND 4),
    CONSTRAINT ck_dim_date_month CHECK (month_num BETWEEN 1 AND 12)
);

-- -----------------------------------------------------------------------------
-- 5. Fact: Employee Compensation (1 row per active validated employee)
-- -----------------------------------------------------------------------------
CREATE TABLE fact_employee_compensation (
    employee_key        NUMBER(10)     GENERATED BY DEFAULT AS IDENTITY,
    employee_id         VARCHAR2(20 CHAR)   NOT NULL,
    full_name           VARCHAR2(120 CHAR)  NOT NULL,
    department_key      NUMBER(10)     NOT NULL,
    salary_band_key     NUMBER(10)     NOT NULL,
    hire_date_key       NUMBER(8)      NOT NULL,
    hire_date           DATE           NOT NULL,
    job_title           VARCHAR2(120 CHAR)  NOT NULL,
    job_level           VARCHAR2(30 CHAR)   NOT NULL,
    education_level     VARCHAR2(40 CHAR)   NOT NULL,
    employment_type     VARCHAR2(30 CHAR)   NOT NULL,
    location            VARCHAR2(60 CHAR)   NOT NULL,
    base_salary         NUMBER(12, 2)  NOT NULL,
    bonus               NUMBER(12, 2)  NOT NULL,
    total_compensation  NUMBER(12, 2)  NOT NULL,
    CONSTRAINT pk_fact_emp_comp PRIMARY KEY (employee_key),
    CONSTRAINT uq_fact_emp_id UNIQUE (employee_id),
    CONSTRAINT fk_fact_department FOREIGN KEY (department_key) REFERENCES dim_department (department_key),
    CONSTRAINT fk_fact_salary_band FOREIGN KEY (salary_band_key) REFERENCES dim_salary_band (salary_band_key),
    CONSTRAINT fk_fact_hire_date FOREIGN KEY (hire_date_key) REFERENCES dim_date (date_key),
    CONSTRAINT ck_fact_job_level CHECK (job_level IN ('Junior', 'Mid', 'Senior', 'Lead', 'Director')),
    CONSTRAINT ck_fact_emp_type CHECK (employment_type IN ('Full-Time', 'Part-Time', 'Contract')),
    CONSTRAINT ck_fact_base_salary CHECK (base_salary > 0),
    CONSTRAINT ck_fact_bonus CHECK (bonus >= 0),
    CONSTRAINT ck_fact_total_comp CHECK (total_compensation = base_salary + bonus)
);

-- Indexes for department aggregations, ranking, and monthly hiring trend queries
CREATE INDEX idx_fact_dept_salary ON fact_employee_compensation (department_key, base_salary DESC);
CREATE INDEX idx_fact_hire_date   ON fact_employee_compensation (hire_date);
CREATE INDEX idx_fact_sal_band    ON fact_employee_compensation (salary_band_key);

-- -----------------------------------------------------------------------------
-- 6. Data Quality Quarantine Audit Table
-- -----------------------------------------------------------------------------
CREATE TABLE dq_quarantine_audit (
    quarantine_id       NUMBER(10)     GENERATED BY DEFAULT AS IDENTITY,
    employee_id         VARCHAR2(20 CHAR)   NOT NULL,
    department_name     VARCHAR2(100 CHAR),
    hire_date           DATE,
    base_salary         NUMBER(12, 2),
    record_updated_at   TIMESTAMP,
    issue_code          VARCHAR2(50 CHAR)   NOT NULL,
    resolution_note     VARCHAR2(500 CHAR)  NOT NULL,
    quarantined_at      TIMESTAMP      DEFAULT SYSTIMESTAMP NOT NULL,
    CONSTRAINT pk_dq_quarantine PRIMARY KEY (quarantine_id)
);
