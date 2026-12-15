# 02 — Star Schema & Entity-Relationship Diagram

## 1. Star-Schema Architecture

The analytical data warehouse uses a clean **Star Schema** centered on `fact_employee_compensation` at a grain of **one row per active, deduplicated employee**, surrounded by three conformed dimensions (`dim_department`, `dim_salary_band`, `dim_date`), plus an operational audit table (`dq_quarantine_audit`) and staging table (`stg_hr_salaries_raw`).

```mermaid
erDiagram
    DIM_DEPARTMENT ||--o{ FACT_EMPLOYEE_COMPENSATION : "department_key (1:N)"
    DIM_SALARY_BAND ||--o{ FACT_EMPLOYEE_COMPENSATION : "salary_band_key (1:N)"
    DIM_DATE ||--o{ FACT_EMPLOYEE_COMPENSATION : "hire_date_key (1:N)"

    DIM_DEPARTMENT {
        NUMBER department_key PK
        VARCHAR2 department_code UK
        VARCHAR2 department_name UK
        VARCHAR2 department_group
    }

    DIM_SALARY_BAND {
        NUMBER salary_band_key PK
        VARCHAR2 salary_band_label UK
        NUMBER min_salary
        NUMBER max_salary
        NUMBER band_sort_order
    }

    DIM_DATE {
        NUMBER date_key PK
        DATE full_date UK
        NUMBER year_num
        NUMBER quarter_num
        VARCHAR2 quarter_label
        NUMBER month_num
        VARCHAR2 month_name
        VARCHAR2 month_short
        CHAR year_month
    }

    FACT_EMPLOYEE_COMPENSATION {
        NUMBER employee_key PK
        VARCHAR2 employee_id UK
        VARCHAR2 full_name
        NUMBER department_key FK
        NUMBER salary_band_key FK
        NUMBER hire_date_key FK
        DATE hire_date
        VARCHAR2 job_title
        VARCHAR2 job_level
        VARCHAR2 education_level
        VARCHAR2 employment_type
        VARCHAR2 location
        NUMBER base_salary
        NUMBER bonus
        NUMBER total_compensation
    }

    STG_HR_SALARIES_RAW {
        VARCHAR2 employee_id
        VARCHAR2 full_name
        VARCHAR2 department_name
        DATE hire_date
        NUMBER base_salary
        NUMBER bonus
        TIMESTAMP record_updated_at
    }

    DQ_QUARANTINE_AUDIT {
        NUMBER quarantine_id PK
        VARCHAR2 employee_id
        VARCHAR2 department_name
        DATE hire_date
        NUMBER base_salary
        VARCHAR2 issue_code
        VARCHAR2 resolution_note
        TIMESTAMP quarantined_at
    }
```

---

## 2. ETL & Semantic Data Flow

```mermaid
flowchart LR
    RAW["Raw CSV<br/>(216 rows)"] --> PY["Python Cleaning<br/>clean_hr_data.py"]
    PY -->|"200 Validated Rows"| PROC["Processed Star-Schema CSVs<br/>(fact + 3 dims)"]
    PY -->|"16 Defective Rows"| QUAR["data_quality_quarantine.csv<br/>(Audit Trail)"]
    RAW --> SQLLDR["Oracle SQL*Loader<br/>stg_hr_salaries_raw"]
    SQLLDR --> MERGE["02_load_data.sql<br/>(MERGE + ROW_NUMBER)"]
    PROC --> VERIFY["verify_calculations.py<br/>(SQL vs Manual Check)"]
    MERGE --> VIEWS["04_reporting_views.sql<br/>(Oracle Reporting Views)"]
    PROC --> PBI["Power BI Desktop (.pbix)<br/>Slicers + Drill-Down + Salary Bands"]
    VIEWS --> PBI
```

---

## 3. Table Grain & Cardinality Reference

| Table | Role | Grain | Row Count (Current Batch) | Primary Key |
|---|---|---|---:|---|
| `dim_department` | Dimension | 1 row per canonical department | 6 | `department_key` |
| `dim_salary_band` | Dimension | 1 row per compensation tier | 5 | `salary_band_key` |
| `dim_date` | Dimension | 1 row per distinct hire date | 185 | `date_key` (`YYYYMMDD`) |
| `fact_employee_compensation` | Fact | 1 row per active validated employee | 200 | `employee_key` (`employee_id` unique) |
| `dq_quarantine_audit` | Audit | 1 row per quarantined / superseded record | 16 | `quarantine_id` |
