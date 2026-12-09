/* =============================================================================
37_model_frame.sql — Q8: the modelling table for the fare-drivers regression
--------------------------------------------------------------------------------
Question : What drives fares once everything else is held constant? This file
           only prepares the rows and categories; the regression itself is
           fitted in src/model.py (statsmodels OLS on log price).
Method   : One row per include_in_analysis fare (price outliers stay in; see
           20_clean: the IQR rule flags most last-minute fares, which are the
           signal, not noise).
           Categorical predictors, all as labelled text:
           - days_left_bucket: 01-03, 04-07, 08-15, 16-21, 22-30, 31-49.
             01-03 is the last-minute baseline used everywhere; roughly weekly
             steps through the steep part of the curve; 22-30 is where the
             typical best window starts (median day 22); 31-49 is the plateau.
             Revised after the first fit's residual check: the boundary was
             first 08-14 / 15-21, but day 15 is a half-way day on the
             two-week fare cliff (economy median ₹9,178 at day 14, ₹7,803 at
             day 15, ₹5,772 at day 16; day 15 is 20%+ above day 16 on 23 of
             30 routes), so it sat badly with the cheap days 16-21. The cliff
             is between 15 and 16, so that is where the boundary now is.
           - airline, route, dep_bucket (Kaggle's six slots), stops_group
             ('0', '1', '2+'), travel_weekday, cabin_class.
           - days_left (integer) is kept for the companion weekday model,
             which uses a smooth curve in days_left instead of buckets.
           - log_price = ln(price_inr): fares are right-skewed and effects are
             multiplicative, so a coefficient b reads as 100*(exp(b)-1) %.
           Baselines (set in model.py) = the most common level of each factor
           across all fares, so every effect reads "vs the typical flight".
Caveats  : - Weekday is NOT put in the bucket model: each days_left value is a
             single travel date and weekday (one scrape), so weekday dummies
             next to buckets soak up the slope of the curve inside each
             bucket (see model.py).
           - flight_code is carried only to compute cluster-robust standard
             errors as a check (the same flight appears on many dates).
============================================================================= */

CREATE OR REPLACE VIEW q8_model_frame AS
SELECT
    fare_id,
    cabin_class,
    airline,
    route,
    dep_bucket,
    CASE stops WHEN 0 THEN '0' WHEN 1 THEN '1' ELSE '2+' END AS stops_group,
    travel_weekday,
    days_left,
    CASE
        WHEN days_left <= 3  THEN '01-03'
        WHEN days_left <= 7  THEN '04-07'
        WHEN days_left <= 15 THEN '08-15'
        WHEN days_left <= 21 THEN '16-21'
        WHEN days_left <= 30 THEN '22-30'
        ELSE                      '31-49'
    END                                                      AS days_left_bucket,
    flight_code,
    is_price_outlier,
    price_inr,
    ln(price_inr)                                            AS log_price
FROM fares
WHERE include_in_analysis;
