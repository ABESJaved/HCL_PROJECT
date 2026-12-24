"""Unified zero-dependency orchestrator for the HR & Education analytics pipeline.

Runs:
1. Data cleaning & Star-Schema export (clean_hr_data.py)
2. SQLite database build, views, & analytical SQL query exports (run_sqlite_pipeline.py)
3. SQL-vs-manual calculation & output verification (verify_calculations.py)
4. Executive KPI JSON & chart generation (generate_analysis_and_charts.py)
5. Interactive standalone HTML preview build (build_dashboard_preview.py)
"""

from __future__ import annotations

import argparse
import time
from datetime import date
from pathlib import Path

from build_dashboard_preview import build_preview_html
from clean_hr_data import _mirror_outputs, clean_dataset
from generate_analysis_and_charts import build_kpis_json, validate_chart_outputs
from hr_config import DEFAULT_AS_OF_DATE
from render_charts_svg import render_charts_svg
from run_sqlite_pipeline import run_sqlite_pipeline
from verify_calculations import verify_all


def run_full_pipeline(
    project_root: Path,
    as_of_date: date = DEFAULT_AS_OF_DATE,
    work_dir: Path | None = None,
    chart_format: str = "svg",
) -> dict[str, object]:
    """Execute the full stdlib pipeline inside project_root (or isolated work_dir)."""
    start = time.perf_counter()
    target_root = work_dir or project_root
    raw_path = project_root / "data" / "raw" / "hr_education_salaries_raw.csv"
    processed_dir = target_root / "data" / "processed"
    clean_dir = target_root / "data" / "clean"
    db_path = target_root / "data" / "hr_analytics.db"
    reports_dir = target_root / "reports"
    outputs_dir = reports_dir / "sql_outputs"
    charts_dir = reports_dir / "charts"
    preview_path = target_root / "powerbi" / "dashboard_preview.html"

    summary = clean_dataset(raw_path, processed_dir, as_of_date=as_of_date)
    _mirror_outputs(processed_dir, clean_dir)

    exported = run_sqlite_pipeline(
        schema_path=project_root / "sql" / "schema_sqlite.sql",
        queries_path=project_root / "sql" / "queries_sqlite.sql",
        clean_dir=clean_dir,
        db_path=db_path,
        outputs_dir=outputs_dir,
        views_path=project_root / "sql" / "views_sqlite.sql",
    )

    verified = verify_all(
        processed_dir=processed_dir,
        schema_path=project_root / "sql" / "schema_sqlite.sql",
        outputs_dir=outputs_dir,
    )

    kpis_path = build_kpis_json(processed_dir, reports_dir)
    rendered_charts: list[Path] = []
    if chart_format in ("svg", "both"):
        svgs = render_charts_svg(kpis_path, charts_dir)
        validate_chart_outputs(svgs)
        rendered_charts.extend(svgs)

    preview_html = build_preview_html(
        clean_csv=processed_dir / "hr_salaries_clean.csv",
        quarantine_csv=processed_dir / "data_quality_quarantine.csv",
        summary_json=processed_dir / "cleaning_summary.json",
        out_path=preview_path,
    )

    elapsed = round(time.perf_counter() - start, 3)
    return {
        "elapsed_seconds": elapsed,
        "clean_row_count": summary.clean_row_count,
        "quarantined_row_count": summary.quarantined_row_count,
        "sql_queries_exported": len(exported),
        "charts_rendered": len(rendered_charts),
        "kpis_path": str(kpis_path),
        "preview_path": str(preview_html),
        "verified_headcount": verified["overall_kpis"]["active_headcount"],  # type: ignore[index]
    }


def main() -> None:
    project_root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(description="Run the complete HR & Education analytics pipeline.")
    parser.add_argument("--as-of-date", type=date.fromisoformat, default=DEFAULT_AS_OF_DATE.isoformat())
    parser.add_argument("--work-dir", type=Path, default=None, help="Optional isolated output root directory.")
    parser.add_argument("--chart-format", choices=("svg", "none"), default="svg")
    args = parser.parse_args()

    result = run_full_pipeline(
        project_root=project_root,
        as_of_date=args.as_of_date,
        work_dir=args.work_dir,
        chart_format=args.chart_format,
    )
    print(f"Pipeline completed in {result['elapsed_seconds']}s:")
    for key, value in result.items():
        if key != "elapsed_seconds":
            print(f"  - {key}: {value}")


if __name__ == "__main__":
    main()
