// =============================================================================
// power_query_m_transforms.m
// Power Query M scripts for importing Star Schema CSVs into Power BI Desktop
// Update ProjectFolder parameter before refreshing in Power BI Desktop.
// =============================================================================

// Parameter: Create a Text parameter named ProjectFolder pointing to your local data/processed directory.
// Example:   ProjectFolder = "<REPO_ROOT>\data\processed"
// (Never commit a machine-specific username path into source control.)

// -----------------------------------------------------------------------------
// Query 1: dim_department
// -----------------------------------------------------------------------------
let
    Source = Csv.Document(File.Contents(ProjectFolder & "\dim_department.csv"), [Delimiter=",", Columns=4, Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    PromotedHeaders = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    TypedTable = Table.TransformColumnTypes(PromotedHeaders, {
        {"department_key", Int64.Type},
        {"department_code", type text},
        {"department_name", type text},
        {"department_group", type text}
    })
in
    TypedTable

// -----------------------------------------------------------------------------
// Query 2: dim_salary_band
// -----------------------------------------------------------------------------
let
    Source = Csv.Document(File.Contents(ProjectFolder & "\dim_salary_band.csv"), [Delimiter=",", Columns=5, Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    PromotedHeaders = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    TypedTable = Table.TransformColumnTypes(PromotedHeaders, {
        {"salary_band_key", Int64.Type},
        {"salary_band_label", type text},
        {"min_salary", Int64.Type},
        {"max_salary", Int64.Type},
        {"band_sort_order", Int64.Type}
    })
in
    TypedTable

// -----------------------------------------------------------------------------
// Query 3: dim_date
// -----------------------------------------------------------------------------
let
    Source = Csv.Document(File.Contents(ProjectFolder & "\dim_date.csv"), [Delimiter=",", Columns=9, Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    PromotedHeaders = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    TypedTable = Table.TransformColumnTypes(PromotedHeaders, {
        {"date_key", Int64.Type},
        {"full_date", type date},
        {"year_num", Int64.Type},
        {"quarter_num", Int64.Type},
        {"quarter_label", type text},
        {"month_num", Int64.Type},
        {"month_name", type text},
        {"month_short", type text},
        {"year_month", type text}
    })
in
    TypedTable

// -----------------------------------------------------------------------------
// Query 4: fact_employee_compensation
// -----------------------------------------------------------------------------
let
    Source = Csv.Document(File.Contents(ProjectFolder & "\fact_employee_compensation.csv"), [Delimiter=",", Columns=15, Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    PromotedHeaders = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    TypedTable = Table.TransformColumnTypes(PromotedHeaders, {
        {"employee_key", Int64.Type},
        {"employee_id", type text},
        {"full_name", type text},
        {"department_key", Int64.Type},
        {"salary_band_key", Int64.Type},
        {"hire_date_key", Int64.Type},
        {"hire_date", type date},
        {"job_title", type text},
        {"job_level", type text},
        {"education_level", type text},
        {"employment_type", type text},
        {"location", type text},
        {"base_salary", Currency.Type},
        {"bonus", Currency.Type},
        {"total_compensation", Currency.Type}
    })
in
    TypedTable
