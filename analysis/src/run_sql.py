"""Run the numbered SQL files in analysis/sql/ against when2fly.duckdb.

Usage:
    python analysis/src/run_sql.py load       # 00_load, 10_staging, 20_clean, 21_reconcile
    python analysis/src/run_sql.py analysis   # every 3*_*.sql analysis file,
                                              # then CSV exports + charts

All logic lives in the SQL files; this script only runs them in order,
exports the result tables to analysis/exports/*.csv, draws the charts
(src/charts.py) and prints a short summary. SQL paths are relative to
analysis/, so the working directory is switched there before anything runs.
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
EXPORT_DIR = ANALYSIS_DIR / "exports"

STAGES = {
    # Pipeline: raw -> staged -> clean (flags) -> reconciliation vs Kaggle.
    "load": ["00_*.sql", "10_*.sql", "20_*.sql", "21_*.sql"],
    # Analyses 30-39 (questions 1-8 in SPEC section 6).
    "analysis": ["3[0-9]_*.sql"],
}

# Result tables written to exports/<name>.csv after the analysis stage.
EXPORT_TABLES = [
    "q1_booking_curve",          # daily curve with best window flagged (view)
    "q1_best_window",
    "q1_window_sensitivity",
    "q1_steepest_jump",
    "q2_airline_by_route",
    "q2_airline_by_window",
    "q2_airline_spread",
    "q3_departure_time",
    "q4_stops",
    "q4_stops_within_airline",
    "q5_day_of_week",
    "q5_day_of_week_summary",
    "q6_fare_per_hour",
    "q6_class_premium",
    "q6_class_premium_summary",
    "q7_confounding_levels",
    "q7_class_mix",
    "q7_cells",
]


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
        if stage == "analysis":
            export_csvs(con)
            make_charts(con)
    finally:
        con.close()
    print(f"Database: {DB_PATH.relative_to(ANALYSIS_DIR.parent)}")


def export_csvs(con: duckdb.DuckDBPyConnection) -> None:
    EXPORT_DIR.mkdir(exist_ok=True)
    print("\nCSV exports")
    for table in EXPORT_TABLES:
        path = EXPORT_DIR / f"{table}.csv"
        con.execute(f"COPY (SELECT * FROM {table}) TO '{path}' (HEADER, DELIMITER ',')")
        rows = con.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
        print(f"  {path.relative_to(ANALYSIS_DIR)!s:<42} {rows:>6,} rows")


def make_charts(con: duckdb.DuckDBPyConnection) -> None:
    import charts  # local module in src/; imported late so `load` needs no matplotlib

    print("\nCharts")
    for path in charts.make_all(con):
        print(f"  {path.relative_to(ANALYSIS_DIR)}")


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
