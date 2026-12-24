# Changelog

All notable changes to `HCL_PROJECT` are documented in this file.

## [Unreleased]

### Added
- Contiguous department-year spines in SQLite and Oracle Q7 so year-over-year hiring deltas include zero-hire years.
- Spreadsheet formula-prefix protection for text values in Streamlit filtered CSV downloads.
- Stronger CSV and JSON input checks for UTF-8 BOMs, duplicate or blank headers, malformed rows, and parse diagnostics.
- Atomic CSV/JSON artifact writes and staged SQLite database replacement to preserve previous outputs after failed runs.
- SQL export filename/path validation and documentation checks that compare exact query output names.
- Dynamic dashboard cutoff metadata and source-file cache invalidation.
- Matching exact `total_compensation = base_salary + bonus` constraints in SQLite and Oracle.
- Additional validation for whole-number compensation, timezone-mixed duplicate timestamps, and CLI cutoff dates.
- Verification coverage for all ten SQL exports, including rank, workforce, payroll, and bonus consistency checks.
- End-to-end reproducibility coverage for generated reports, charts, and dashboard preview artifacts.

### Fixed
- Updated the README overview to reflect the current 10-query and PNG/SVG feature set.

### Tests
- Expanded the automated suite from 33 to 65 tests, including CSV/JSON edge cases, database preservation, schema constraints, and repeat-run reproducibility.

## [1.1.0] - 2026-12-24

### Added
- Shared zero-dependency core modules (`scripts/hr_config.py`, `scripts/io_utils.py`, `scripts/exceptions.py`, `scripts/db_utils.py`).
- Unified pipeline orchestrator (`scripts/run_pipeline.py`) and doc-metric sync checker (`scripts/check_docs_sync.py`).
- Pure-Python SVG chart renderer (`scripts/render_charts_svg.py`) for headless/Linux environments.
- Additional SQLite analytical queries (`q8` location summary, `q9` job-level progression, `q10` bonus ratio) and reporting views (`sql/views_sqlite.sql`).
- Extracted pure-Python Streamlit logic (`app/dashboard_logic.py`) and enhanced interactive controls.
- GitHub Actions CI workflow (`.github/workflows/ci.yml`), `pyproject.toml`, `LICENSE`, `.editorconfig`, `CONTRIBUTING.md`.
- Comprehensive unit, contract, and end-to-end reproducibility test suites under `tests/` (`33` passing tests).

### Fixed
- `sql/queries_sqlite.sql`: Continuous monthly calendar CTE in Q4 so zero-hire month `2026-09` is included for accurate `LAG()` MoM deltas.
- `scripts/clean_hr_data_pandas.py`: Exact-duplicate check now compares all 11 business columns instead of 8.
- `scripts/clean_hr_data.py`: Eliminated duplicate execution in `main()`, added strict schema/malformed-record/unknown-department validation.
- `scripts/build_dashboard_preview.py`: Fixed HTML escaping (XSS risk) and removed silent 60-row truncation.
- `scripts/render_charts_windows.ps1`: Replaced hardcoded axis maxima and label text with dynamic values and fixed brush disposal.
- `sql/02_load_data.sql`: Applied canonical department mapping in quarantine audit, distinguished duplicate types, and prevented duplicate audit rows on rerun.
- `powerbi/power_query_m_transforms.m`: Removed hardcoded local Windows path and updated `QuoteStyle.Csv`.
- `powerbi/POWER_BI_DASHBOARD_GUIDE.md`: Fixed `dim_date[year_month]` sort-by-column configuration.
- Documentation: Fixed `dim_date` row count (`185` -> `180`), duplicate heading numbering, and missing data dictionary columns.

## [1.0.0] - 2026-12-15

### Added
- Initial P1–P13 deliverables: synopsis, SRS, data dictionary, reproducible dataset generator, Python/pandas cleaners, Star Schema DDL (SQLite & Oracle), 7 SQL queries, verification script, KPIs, 4 PNG charts, Colab notebook, Streamlit app, Power BI guide/DAX/M/preview, and 9 baseline tests.
