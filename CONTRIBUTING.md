# Contributing to HCL_PROJECT

Thank you for contributing to the HR & Education Salary and Hiring Trends analytics project.

## Development Setup

Core pipeline scripts and automated tests require **zero third-party dependencies** (Python 3.10+ standard library).

```powershell
# Optional: install dependencies for Streamlit, pandas script, and matplotlib charts
pip install -r requirements.txt
```

## Coding Conventions

- Follow `.editorconfig` formatting (UTF-8, 4 spaces for Python, 2 spaces for Markdown/YAML/JSON).
- Keep core CLI scripts (`scripts/clean_hr_data.py`, `scripts/run_sqlite_pipeline.py`, `scripts/verify_calculations.py`, `scripts/generate_analysis_and_charts.py`) free of third-party runtime dependencies.
- Reuse shared constants, schemas, and I/O helpers from `scripts/hr_config.py`, `scripts/io_utils.py`, and `scripts/db_utils.py`.
- Never silently drop raw records; every excluded row must be quarantined with an explicit `issue_code` and `resolution_note`.

## Standard Pipeline Execution Order

```powershell
python scripts/run_pipeline.py --as-of-date 2026-12-15
python -m unittest discover -s tests -v
```

## Pull Request Checklist

1. All unit and contract tests pass (`python -m unittest discover -s tests -v`).
2. `python scripts/verify_calculations.py` confirms `0.0000` SQL-vs-manual discrepancy.
3. `python scripts/check_docs_sync.py` reports zero stale metrics in documentation.
4. Any new CSV column is documented in `docs/data_dictionary.csv` and `docs/02_data_dictionary.md`.
