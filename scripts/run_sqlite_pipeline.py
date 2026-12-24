"""Build SQLite database from sql/schema_sqlite.sql, load cleaned Star-Schema
CSVs, create reporting views, execute analytical queries in sql/queries_sqlite.sql,
and export each result to CSV.
"""

from __future__ import annotations

import argparse
import csv
import logging
import re
import sqlite3
import tempfile
from pathlib import Path

from db_utils import load_star_schema_into_sqlite
from exceptions import SchemaValidationError

logger = logging.getLogger(__name__)


def _parse_named_queries(sql_text: str) -> list[tuple[str, str]]:
    """Split sql/queries_sqlite.sql into (output_filename, sql_statement) pairs."""
    pattern = re.compile(r"^--\s*QUERY:\s*(\S+\.csv)", re.MULTILINE)
    matches = list(pattern.finditer(sql_text))
    if not matches:
        raise SchemaValidationError("No '-- QUERY: <name>.csv' markers found in SQL file.")

    queries: list[tuple[str, str]] = []
    seen_names: set[str] = set()
    for idx, match in enumerate(matches):
        filename = match.group(1)
        if Path(filename).name != filename or "/" in filename or "\\" in filename:
            raise SchemaValidationError(f"Query output must be a filename, not a path: {filename}")
        if filename in seen_names:
            raise SchemaValidationError(f"Duplicate query output filename detected: {filename}")
        seen_names.add(filename)

        start = match.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(sql_text)
        stmt = sql_text[start:end].strip().rstrip(";")
        if not stmt:
            raise SchemaValidationError(f"Empty SQL statement for query target: {filename}")
        queries.append((filename, stmt))
    return queries


def run_sqlite_pipeline(
    schema_path: Path,
    queries_path: Path,
    clean_dir: Path,
    db_path: Path,
    outputs_dir: Path,
    views_path: Path | None = None,
) -> list[tuple[str, int]]:
    """Create SQLite DB, load CSVs, apply views, execute all queries, and save CSV results."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    outputs_dir.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix=f".{db_path.stem}-", dir=db_path.parent) as temp_dir:
        staged_db_path = Path(temp_dir) / db_path.name
        conn = sqlite3.connect(staged_db_path)
        try:
            counts = load_star_schema_into_sqlite(conn, schema_path, clean_dir)
            logger.info("Loaded SQLite star schema: %s", counts)

            if views_path is not None and views_path.exists():
                conn.executescript(views_path.read_text(encoding="utf-8"))
                conn.commit()
                logger.info("Applied SQLite reporting views from %s", views_path)

            conn.execute("PRAGMA query_only = ON")
            with tempfile.TemporaryDirectory(prefix=".sql-exports-", dir=outputs_dir) as staged_outputs_dir:
                staged_outputs_path = Path(staged_outputs_dir)
                exported: list[tuple[str, int]] = []
                for out_name, stmt in _parse_named_queries(queries_path.read_text(encoding="utf-8")):
                    cur = conn.execute(stmt)
                    headers = [desc[0] for desc in cur.description]
                    rows = cur.fetchall()
                    out_file = staged_outputs_path / out_name
                    with out_file.open("w", newline="", encoding="utf-8") as fh:
                        writer = csv.writer(fh)
                        writer.writerow(headers)
                        writer.writerows(rows)
                    exported.append((out_name, len(rows)))
                for out_name, _ in exported:
                    (staged_outputs_path / out_name).replace(outputs_dir / out_name)
        finally:
            conn.close()

        staged_db_path.replace(db_path)
        return exported


def main() -> None:
    root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(description="Build SQLite Star Schema DB and export analytical SQL outputs.")
    parser.add_argument("--schema", type=Path, default=root / "sql" / "schema_sqlite.sql")
    parser.add_argument("--queries", type=Path, default=root / "sql" / "queries_sqlite.sql")
    parser.add_argument("--views", type=Path, default=root / "sql" / "views_sqlite.sql")
    parser.add_argument("--clean-dir", type=Path, default=root / "data" / "clean")
    parser.add_argument("--db-path", type=Path, default=root / "data" / "hr_analytics.db")
    parser.add_argument("--outputs-dir", type=Path, default=root / "reports" / "sql_outputs")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO if args.verbose else logging.WARNING,
        format="%(levelname)s: %(message)s",
    )

    exported = run_sqlite_pipeline(
        schema_path=args.schema,
        queries_path=args.queries,
        clean_dir=args.clean_dir,
        db_path=args.db_path,
        outputs_dir=args.outputs_dir,
        views_path=args.views,
    )
    print("SQLite DB built and queries exported:")
    for name, count in exported:
        print(f"  - {name}: {count} rows")


if __name__ == "__main__":
    main()
