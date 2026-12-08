"""Shared fixtures: a read-only connection to the built DuckDB database."""

from pathlib import Path

import duckdb
import pytest

DB_PATH = Path(__file__).resolve().parents[1] / "data" / "when2fly.duckdb"


@pytest.fixture(scope="session")
def con():
    # The database is built from git-ignored raw CSVs, so it will not exist on a
    # fresh clone or in CI. Skip (loudly) rather than fail there.
    if not DB_PATH.exists():
        pytest.skip(f"{DB_PATH.name} not built; run `make load` first")
    connection = duckdb.connect(str(DB_PATH), read_only=True)
    yield connection
    connection.close()


@pytest.fixture(scope="session")
def scalar(con):
    """Run a query and return its single value."""

    def _scalar(sql: str):
        return con.execute(sql).fetchone()[0]

    return _scalar
