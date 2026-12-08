"""Data-quality tests on the `fares` table built by `make load`."""

import pytest

CITIES = {"Delhi", "Mumbai", "Bangalore", "Kolkata", "Hyderabad", "Chennai"}
ANALYSIS_AIRLINES = {"Air India", "AirAsia", "Go First", "IndiGo", "SpiceJet", "Vistara"}
SMALL_AIRLINES = {"Star Air", "TruJet"}
BUCKETS = {"Late_Night", "Early_Morning", "Morning", "Afternoon", "Evening", "Night"}

KEY_COLUMNS = [
    "fare_id", "cabin_class", "travel_date", "travel_weekday", "days_left",
    "airline", "airline_code", "flight_code", "source_city", "destination_city",
    "source_code", "destination_code", "route", "dep_time", "arr_time",
    "dep_bucket", "arr_bucket", "duration_min", "stops", "price_inr",
    "is_duplicate", "is_impossible_duration", "is_price_outlier",
    "is_small_airline", "include_in_analysis",
]


def distinct(con, column, where="TRUE"):
    rows = con.execute(f"SELECT DISTINCT {column} FROM fares WHERE {where}").fetchall()
    return {row[0] for row in rows}


def test_every_raw_row_is_kept(scalar):
    raw = scalar("SELECT (SELECT count(*) FROM raw_economy) + (SELECT count(*) FROM raw_business)")
    assert scalar("SELECT count(*) FROM fares") == raw == 300_261


def test_fare_id_is_unique(scalar):
    assert scalar("SELECT count(*) - count(DISTINCT fare_id) FROM fares") == 0


@pytest.mark.parametrize("column", KEY_COLUMNS)
def test_no_nulls_in_key_columns(scalar, column):
    assert scalar(f"SELECT count(*) FROM fares WHERE {column} IS NULL") == 0


def test_cities_are_the_six_metros(con):
    assert distinct(con, "source_city") == CITIES
    assert distinct(con, "destination_city") == CITIES


def test_airlines_are_known(con):
    assert distinct(con, "airline") == ANALYSIS_AIRLINES | SMALL_AIRLINES
    assert distinct(con, "airline", "include_in_analysis") == ANALYSIS_AIRLINES
    assert distinct(con, "airline", "is_small_airline") == SMALL_AIRLINES


def test_business_class_is_only_vistara_and_air_india(con):
    assert distinct(con, "airline", "cabin_class = 'Business'") == {"Vistara", "Air India"}


def test_categorical_values(con):
    assert distinct(con, "cabin_class") == {"Economy", "Business"}
    assert distinct(con, "dep_bucket") == BUCKETS
    assert distinct(con, "arr_bucket") == BUCKETS
    assert distinct(con, "stops") == {0, 1, 2}


def test_days_left_is_1_to_49(scalar):
    assert scalar("SELECT min(days_left) FROM fares") == 1
    assert scalar("SELECT max(days_left) FROM fares") == 49
    assert scalar("SELECT count(DISTINCT days_left) FROM fares") == 49


def test_one_travel_date_per_days_left(scalar):
    # days_left is derived from a single inferred scrape date.
    assert scalar(
        "SELECT max(n) FROM (SELECT count(DISTINCT travel_date) AS n FROM fares GROUP BY days_left)"
    ) == 1


def test_price_is_positive(scalar):
    assert scalar("SELECT count(*) FROM fares WHERE price_inr <= 0") == 0


def test_duration_is_positive(scalar):
    assert scalar("SELECT count(*) FROM fares WHERE duration_min <= 0") == 0


def test_source_differs_from_destination(scalar):
    assert scalar("SELECT count(*) FROM fares WHERE source_city = destination_city") == 0


def test_thirty_directed_routes_in_each_class(con):
    rows = con.execute(
        "SELECT cabin_class, count(DISTINCT route) FROM fares GROUP BY cabin_class"
    ).fetchall()
    assert dict(rows) == {"Economy": 30, "Business": 30}


def test_flags_are_consistent(scalar):
    # Analysis rows exclude duplicates, impossible durations and small airlines,
    # but keep price outliers (flag, don't delete).
    assert scalar(
        """SELECT count(*) FROM fares
           WHERE include_in_analysis
             AND (is_duplicate OR is_impossible_duration OR is_small_airline)"""
    ) == 0
    assert scalar("SELECT count(*) FROM fares WHERE include_in_analysis AND is_price_outlier") > 0
    assert scalar(
        "SELECT count(*) FROM fares WHERE is_price_outlier <> (price_outlier_side IS NOT NULL)"
    ) == 0
