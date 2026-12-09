"""Invariants of the Q1-Q7 analysis tables built by `make analysis`.

These check the rules stated in the SQL header comments (SPEC section 7):
minimum cell size, the best-window definition, the savings arithmetic, the
weekday detrending window, and the documented confounding reversal.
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


# --- Q5 Day of week ---------------------------------------------------------------


def test_weekday_index_uses_only_full_detrending_windows(scalar):
    # Each date needs a full centred 7-day window (days 4-46), so the
    # booking-curve trend cancels; no last-minute day may leak in.
    assert scalar("SELECT count(*) FROM q5_day_of_week WHERE first_day < 4 OR last_day > 46") == 0


def test_weekday_ranked_only_with_enough_dates(scalar):
    assert scalar(
        "SELECT count(*) FROM q5_day_of_week "
        "WHERE (rank IS NOT NULL) <> (n_dates >= 4) OR (rank IS NOT NULL) <> is_sufficient"
    ) == 0
    # Every route + class has all 7 weekdays.
    assert scalar("SELECT count(*) FROM q5_day_of_week") == ROUTE_CLASSES * 7


# --- Q6 Fair comparisons ----------------------------------------------------------


def test_fare_per_hour_ranks_only_sufficient_routes(scalar):
    assert scalar(
        f"SELECT count(*) FROM q6_fare_per_hour "
        f"WHERE (rank_by_fare_per_hour IS NOT NULL) <> (n >= {MIN_N})"
    ) == 0


def test_fare_per_hour_is_non_stop_flight_time(scalar):
    # Non-stop flight hours must stay under the 5 h cap used in 20_clean.
    assert scalar("SELECT max(median_flight_hours) FROM q6_fare_per_hour") <= 5


def test_class_premium_needs_both_cabins(scalar):
    assert scalar(
        f"SELECT count(*) FROM q6_class_premium WHERE premium_x IS NOT NULL "
        f"AND (n_economy < {MIN_N} OR n_business < {MIN_N})"
    ) == 0
    # Sanity: on the same airline and route, business always costs more.
    assert scalar("SELECT min(premium_x) FROM q6_class_premium") > 1


# --- Q7 Confounding demo ----------------------------------------------------------


def test_confounding_demo_reverses(scalar):
    # The documented finding: pooled says early morning is cheaper (negative),
    # each class on its own says it is dearer (positive).
    naive = scalar("SELECT diff_pct FROM q7_confounding_levels WHERE level_order = 1")
    within_min = scalar("SELECT min(diff_pct) FROM q7_confounding_levels WHERE level_order IN (2, 3)")
    assert naive < 0 < within_min


def test_confounding_cells_add_up(scalar):
    assert scalar(
        "SELECT count(*) FROM q7_confounding_levels WHERE level_order = 4 "
        "AND cells <> cells_early_dearer + cells_early_cheaper + cells_tied"
    ) == 0
    assert scalar(
        f"SELECT count(*) FROM q7_cells WHERE is_sufficient AND (n_early < {MIN_N} OR n_night < {MIN_N})"
    ) == 0
