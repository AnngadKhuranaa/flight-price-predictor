"""Run the numbered SQL files in analysis/sql/ against when2fly.duckdb.

Usage:
    python analysis/src/run_sql.py load       # 00_load, 10_staging, 20_clean, 21_reconcile
    python analysis/src/run_sql.py analysis   # every 30_*.sql analysis file

All logic lives in the SQL files; this script only runs them in order and
prints a short summary. SQL paths are relative to analysis/, so the working
directory is switched there before anything runs.
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

import duckdb

ANALYSIS_DIR = Path(__file__).resolve().parents[1]
SQL_DIR = ANALYSIS_DIR / "sql"
DB_PATH = ANALYSIS_DIR / "data" / "when2fly.duckdb"

STAGES = {
    # Pipeline: raw -> staged -> clean (flags) -> reconciliation vs Kaggle.
    "load": ["00_*.sql", "10_*.sql", "20_*.sql", "21_*.sql"],
    "analysis": ["30_*.sql"],
}


def sql_files(stage: str) -> list[Path]:
    files: list[Path] = []
    for pattern in STAGES[stage]:
        files.extend(sorted(SQL_DIR.glob(pattern)))
    return files


def run(stage: str) -> None:
    files = sql_files(stage)
    if not files:
        print(f"No SQL files for stage '{stage}' yet ({', '.join(STAGES[stage])}).")
        return

    os.chdir(ANALYSIS_DIR)  # SQL reads data/raw/... relative to analysis/
    con = duckdb.connect(str(DB_PATH))
    try:
        for path in files:
            start = time.perf_counter()
            con.execute(path.read_text())
            print(f"  ran {path.name:<22} {time.perf_counter() - start:5.1f}s")
        if stage == "load":
            print_load_summary(con)
    finally:
        con.close()
    print(f"Database: {DB_PATH.relative_to(ANALYSIS_DIR.parent)}")


def print_load_summary(con: duckdb.DuckDBPyConnection) -> None:
    flags = con.execute(
        """
        SELECT
            count(*),
            count(*) FILTER (WHERE is_duplicate),
            count(*) FILTER (WHERE is_impossible_duration),
            count(*) FILTER (WHERE is_price_outlier),
            count(*) FILTER (WHERE is_small_airline),
            count(*) FILTER (WHERE duration_parse = 'recovered_from_clock'),
            count(*) FILTER (WHERE include_in_analysis)
        FROM fares
        """
    ).fetchone()
    labels = [
        "fares rows",
        "duplicates",
        "impossible durations",
        "price outliers (IQR)",
        "small-airline rows",
        "durations recovered",
        "include_in_analysis",
    ]
    print("\nfares table")
    for label, value in zip(labels, flags):
        print(f"  {label:<22} {value:>8,}")

    print("\nreconciliation vs Kaggle clean CSV")
    for cls, ours, kaggle, matched, unexplained in con.execute(
        "SELECT cabin_class, our_rows, kaggle_rows, matched, ours_only_unexplained "
        "FROM recon_row_counts"
    ).fetchall():
        print(
            f"  {cls:<9} ours {ours:>7,}  kaggle {kaggle:>7,}  "
            f"matched {matched:>7,}  unexplained {unexplained}"
        )


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in STAGES:
        sys.exit(f"usage: run_sql.py {{{'|'.join(STAGES)}}}")
    run(sys.argv[1])
