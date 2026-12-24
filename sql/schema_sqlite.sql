-- =============================================================================
-- schema_sqlite.sql
-- Target RDBMS : SQLite 3.x
-- Purpose      : Star Schema DDL with Primary Keys, Foreign Keys, and CHECK
--                constraints for local/Colab execution.
-- Oracle diffs : See docs/02_star_schema_diagram.md and sql/01_ddl_star_schema.sql
-- =============================================================================

PRAGMA foreign_keys = ON;

DROP TABLE IF EXISTS fact_employee_compensation;
DROP TABLE IF EXISTS dim_department;
DROP TABLE IF EXISTS dim_salary_band;
DROP TABLE IF EXISTS dim_date;

-- 1. Dimension: Department
CREATE TABLE dim_department (
    department_key      INTEGER     NOT NULL PRIMARY KEY,
    department_code     TEXT        NOT NULL UNIQUE,
    department_name     TEXT        NOT NULL UNIQUE,
    department_group    TEXT        NOT NULL
);

-- 2. Dimension: Salary Band
CREATE TABLE dim_salary_band (
    salary_band_key     INTEGER     NOT NULL PRIMARY KEY,
    salary_band_label   TEXT        NOT NULL UNIQUE,
    min_salary          INTEGER     NOT NULL CHECK (min_salary >= 0),
    max_salary          INTEGER     CHECK (max_salary IS NULL OR max_salary >= min_salary),
    band_sort_order     INTEGER     NOT NULL CHECK (band_sort_order BETWEEN 1 AND 10)
);

-- 3. Dimension: Date (Hire Date Grain)
CREATE TABLE dim_date (
    date_key            INTEGER     NOT NULL PRIMARY KEY, -- YYYYMMDD
    full_date           TEXT        NOT NULL UNIQUE,      -- YYYY-MM-DD
    year_num            INTEGER     NOT NULL CHECK (year_num BETWEEN 2000 AND 2100),
    quarter_num         INTEGER     NOT NULL CHECK (quarter_num BETWEEN 1 AND 4),
    quarter_label       TEXT        NOT NULL,
    month_num           INTEGER     NOT NULL CHECK (month_num BETWEEN 1 AND 12),
    month_name          TEXT        NOT NULL,
    month_short         TEXT        NOT NULL,
    year_month          TEXT        NOT NULL              -- YYYY-MM
);

-- 4. Fact: Employee Compensation (1 row per active validated employee)
CREATE TABLE fact_employee_compensation (
    employee_key        INTEGER     NOT NULL PRIMARY KEY,
    employee_id         TEXT        NOT NULL UNIQUE,
    full_name           TEXT        NOT NULL,
    department_key      INTEGER     NOT NULL,
    salary_band_key     INTEGER     NOT NULL,
    hire_date_key       INTEGER     NOT NULL,
    hire_date           TEXT        NOT NULL,
    job_title           TEXT        NOT NULL,
    job_level           TEXT        NOT NULL CHECK (job_level IN ('Junior', 'Mid', 'Senior', 'Lead', 'Director')),
    education_level     TEXT        NOT NULL,
    employment_type     TEXT        NOT NULL CHECK (employment_type IN ('Full-Time', 'Part-Time', 'Contract')),
    location            TEXT        NOT NULL,
    base_salary         INTEGER     NOT NULL CHECK (base_salary > 0),
    bonus               INTEGER     NOT NULL CHECK (bonus >= 0),
    total_compensation  INTEGER     NOT NULL CHECK (total_compensation = base_salary + bonus),
    CONSTRAINT fk_fact_dept FOREIGN KEY (department_key) REFERENCES dim_department (department_key),
    CONSTRAINT fk_fact_band FOREIGN KEY (salary_band_key) REFERENCES dim_salary_band (salary_band_key),
    CONSTRAINT fk_fact_date FOREIGN KEY (hire_date_key) REFERENCES dim_date (date_key)
);

CREATE INDEX idx_sqlite_fact_dept ON fact_employee_compensation (department_key, base_salary DESC);
CREATE INDEX idx_sqlite_fact_hire ON fact_employee_compensation (hire_date_key);
CREATE INDEX idx_sqlite_fact_band ON fact_employee_compensation (salary_band_key);
