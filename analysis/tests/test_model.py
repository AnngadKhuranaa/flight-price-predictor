"""Checks on the Q8 regression outputs written by `make model` (src/model.py).

They test the rules stated in model.py's docstring: one baseline per factor at
0%, % = 100 * (exp(b) - 1), CIs present and around the estimate, the ₹
translation, the most-common-level baseline rule, and no overfitting.
"""

import pytest

MIN_N = 30
MAIN_MODELS = ("economy", "business", "pooled")


@pytest.fixture(scope="module", autouse=True)
def model_built(con):
    built = con.execute(
        "SELECT count(*) FROM information_schema.tables WHERE table_name = 'q8_model_effects'"
    ).fetchone()[0]
    if not built:
        pytest.skip("model tables not built; run `make model` first")


def test_days_left_buckets_cover_every_fare(scalar):
    assert scalar("SELECT count(*) FROM q8_model_frame WHERE days_left_bucket IS NULL") == 0
    assert scalar("SELECT count(*) FROM q8_model_frame") == scalar(
        "SELECT count(*) FROM fares WHERE include_in_analysis"
    )


def test_one_baseline_per_factor_at_zero(scalar):
    assert scalar(
        """
        SELECT count(*) FROM (
            SELECT model, factor, count(*) FILTER (WHERE is_baseline) AS baselines
            FROM q8_model_effects GROUP BY model, factor
        ) WHERE baselines <> 1
        """
    ) == 0
    assert scalar(
        "SELECT count(*) FROM q8_model_effects WHERE is_baseline AND (pct_effect <> 0 OR coef <> 0)"
    ) == 0


def test_percent_is_exp_of_coefficient(scalar):
    assert scalar(
        "SELECT count(*) FROM q8_model_effects WHERE abs(pct_effect - 100 * (exp(coef) - 1)) > 0.01"
    ) == 0


def test_confidence_intervals_present_and_around_estimate(scalar):
    assert scalar(
        """
        SELECT count(*) FROM q8_model_effects
        WHERE NOT is_baseline
          AND (pct_ci_low IS NULL OR isnan(pct_ci_low) OR pct_ci_high IS NULL OR isnan(pct_ci_high)
               OR pct_effect < pct_ci_low OR pct_effect > pct_ci_high
               OR se_clustered <= 0)
        """
    ) == 0


def test_clustered_errors_never_smaller_than_hc3(scalar):
    # The floor in model.fit makes clustered SEs at least the one-way ones, which
    # in practice are far above HC3; a smaller value would mean a wiring bug.
    assert scalar(
        "SELECT count(*) FROM q8_model_effects WHERE NOT is_baseline AND se_clustered < se_hc3"
    ) == 0


def test_rupee_translation(scalar):
    # ₹ uses the unrounded effect; pct_effect is stored to 2 dp (±0.005%), so
    # allow that rounding on the fare plus ₹1 for rounding the rupees.
    assert scalar(
        "SELECT count(*) FROM q8_model_effects "
        "WHERE abs(rupees_at_median - median_fare * pct_effect / 100) > median_fare * 0.00005 + 1"
    ) == 0


def test_baseline_is_most_common_level(scalar):
    # In the pooled model every factor's baseline has the most fares.
    assert scalar(
        """
        SELECT count(*) FROM (
            SELECT factor, max(n) FILTER (WHERE is_baseline) AS base_n, max(n) AS max_n
            FROM q8_model_effects WHERE model = 'pooled' GROUP BY factor
        ) WHERE base_n < max_n
        """
    ) == 0


def test_levels_meet_minimum_sample(scalar):
    assert scalar(f"SELECT count(*) FROM q8_model_effects WHERE (n >= {MIN_N}) <> is_sufficient") == 0


def test_fit_is_sane_and_not_overfitted(scalar):
    assert scalar("SELECT count(*) FROM q8_model_fit WHERE r2 NOT BETWEEN 0 AND 1") == 0
    assert scalar("SELECT max(abs(r2 - holdout_r2)) FROM q8_model_fit") < 0.02
    assert scalar(
        "SELECT sum(n) FILTER (WHERE model IN ('economy', 'business')) "
        "- max(n) FILTER (WHERE model = 'pooled') FROM q8_model_fit"
    ) == 0


def test_every_model_exported(con):
    expected = {"economy", "business", "pooled", "economy_weekday", "business_weekday"}
    for table in ("q8_model_effects", "q8_model_fit"):
        found = {m for (m,) in con.execute(f"SELECT DISTINCT model FROM {table}").fetchall()}
        assert found == expected, table
    # Weekday models export only the weekday factor, with a spline-sensitivity range.
    weekday_rows = con.execute(
        "SELECT count(*), count(*) FILTER (WHERE factor <> 'weekday'), "
        "count(*) FILTER (WHERE spec_min_pct > pct_effect OR spec_max_pct < pct_effect) "
        "FROM q8_model_effects WHERE model LIKE '%_weekday'"
    ).fetchone()
    assert weekday_rows == (14, 0, 0)
