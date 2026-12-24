-- =============================================================================
-- hr_salaries_raw.ctl
-- Oracle SQL*Loader control file to ingest data/raw/hr_education_salaries_raw.csv
-- Usage: sqlldr userid=hr_user/password@orclpdb control=sql/hr_salaries_raw.ctl log=logs/hr_salaries_raw.log bad=logs/hr_salaries_raw.bad discard=logs/hr_salaries_raw.dsc
-- =============================================================================
OPTIONS (SKIP=1, ERRORS=50, SILENT=(HEADER, FEEDBACK))
LOAD DATA
INFILE 'data/raw/hr_education_salaries_raw.csv'
BADFILE 'logs/hr_salaries_raw.bad'
DISCARDFILE 'logs/hr_salaries_raw.dsc'
TRUNCATE INTO TABLE stg_hr_salaries_raw
FIELDS TERMINATED BY ',' OPTIONALLY ENCLOSED BY '"'
TRAILING NULLCOLS
(
    employee_id         CHAR(20),
    full_name           CHAR(120),
    department_name     CHAR(100),
    job_title           CHAR(120),
    job_level           CHAR(30),
    education_level     CHAR(40),
    employment_type     CHAR(30),
    location            CHAR(60),
    hire_date           DATE "YYYY-MM-DD",
    base_salary         DECIMAL EXTERNAL,
    bonus               DECIMAL EXTERNAL,
    record_updated_at   TIMESTAMP "YYYY-MM-DD\"T\"HH24:MI:SS"
)
