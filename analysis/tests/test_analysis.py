"""Invariants of the Q1-Q4 analysis tables built by `make analysis`.

These check the rules stated in the SQL header comments (SPEC section 7):
minimum cell size, the best-window definition and the savings arithmetic.
"""

import pytest

MIN_N = 30
ROUTE_CLASSES = 60  # 30 directed routes x 2 cabin classes


@pytest.fixture(scope="module", autouse=True)
def analysis_built(con):
    built = con.execute(
        "SELECT count(*) FROM information_schema.tables WHERE table_name = 'q1_best_window'"
    ).fetchone()[0]
    if not built:
        pytest.skip("analysis tables not built; run `make analysis` first")


# --- Q1 ------------------------------------------------------------------------


def test_best_window_for_every_route_and_class(scalar):
    assert scalar("SELECT count(*) FROM q1_best_window") == ROUTE_CLASSES
    assert scalar("SELECT count(DISTINCT (cabin_class, route)) FROM q1_best_window") == ROUTE_CLASSES


def test_best_window_is_inside_range_and_contains_floor(scalar):
    # Never overlaps the last-minute baseline (days 1-3); floor day sits inside.
    assert scalar(
        "SELECT count(*) FROM q1_best_window "
        "WHERE from_day < 4 OR to_day > 49 OR from_day > to_day "
        "   OR floor_day NOT BETWEEN from_day AND to_day "
        "   OR window_days <> to_day - from_day + 1"
    ) == 0


def test_best_window_days_are_all_sufficient(scalar):
    assert scalar(
        f"SELECT count(*) FROM q1_booking_curve WHERE in_best_window AND n < {MIN_N}"
    ) == 0


def test_best_window_days_are_near_the_floor(scalar):
    # Every day in the window has a smoothed fare within the tolerance of the floor.
    assert scalar(
        """
        SELECT count(*)
        FROM q1_booking_curve AS c
        JOIN q1_best_window   AS b USING (cabin_class, route)
        JOIN q1_window_sensitivity AS s
          ON s.cabin_class = b.cabin_class AND s.route = b.route AND s.tolerance = b.tolerance
        WHERE c.in_best_window
          AND c.smoothed_7d > s.floor_fare_smoothed * (1 + b.tolerance) + 1  -- +1 for rounding
        """
    ) == 0


def test_savings_arithmetic(scalar):
    assert scalar(
        "SELECT count(*) FROM q1_best_window "
        "WHERE savings_rupees <> median_last_minute - median_best "
        "   OR abs(savings_pct - 100.0 * savings_rupees / median_last_minute) > 0.05"
    ) == 0


def test_steepest_jump_compares_same_weekday(scalar):
    assert scalar("SELECT count(*) FROM q1_steepest_jump WHERE from_day - to_day <> 7") == 0


# --- Q2-Q4: ranking only on sufficient cells ------------------------------------


@pytest.mark.parametrize("table", ["q2_airline_by_route", "q2_airline_by_window", "q3_departure_time"])
def test_small_cells_are_never_ranked(scalar, table):
    rank_col = "window_rank" if table == "q2_airline_by_window" else "rank"
    assert scalar(f"SELECT count(*) FROM {table} WHERE {rank_col} IS NOT NULL AND n < {MIN_N}") == 0
    assert scalar(f"SELECT count(*) FROM {table} WHERE {rank_col} IS NULL AND n >= {MIN_N}") == 0


@pytest.mark.parametrize("table", ["q2_airline_by_route", "q3_departure_time"])
def test_every_route_class_has_a_cheapest(scalar, table):
    assert scalar(f"SELECT count(DISTINCT (cabin_class, route)) FROM {table} WHERE rank = 1") == ROUTE_CLASSES


def test_tags_follow_their_rules(scalar):
    assert scalar(
        "SELECT count(*) FROM q2_airline_by_route WHERE tag = 'Usually cheapest' AND rank <> 1"
    ) == 0
    assert scalar(
        "SELECT count(*) FROM q2_airline_by_route WHERE tag = 'Premium' AND pct_above_cheapest < 100"
    ) == 0


def test_stops_comparison_only_on_sufficient_cells(scalar):
    assert scalar(
        f"SELECT count(*) FROM q4_stops WHERE vs_nonstop_pct IS NOT NULL AND n < {MIN_N}"
    ) == 0
    assert scalar(
        f"SELECT count(*) FROM q4_stops_within_airline WHERE n_nonstop < {MIN_N} OR n_one_stop < {MIN_N}"
    ) == 0
