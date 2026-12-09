/* =============================================================================
34_day_of_week.sql — Q5: which day of the week is cheapest to fly?
--------------------------------------------------------------------------------
Question : On the same route and class, are some travel weekdays dearer than
           others, and by how much?
Why this is not a simple GROUP BY weekday:
           The data is ONE scrape (10 Feb 2022) of 49 travel dates, so each
           days_left value is exactly one travel date and one weekday. Weekday
           and booking window are therefore tangled: Friday's dates are days
           1, 8, ..., 43 and include the dearest last-minute day, while
           Monday's start at day 4. A naive weekday median mostly measures
           the booking curve, not the weekday.
Method   : Ratio to a centred moving average (classic seasonal index),
           within route + cabin class, on q1_curve_daily (30_booking_curve):
           1. For each travel date: index = daily median fare / smoothed_7d,
              where smoothed_7d is the mean of the daily medians over the
              7 dates centred on it (one of each weekday). index 1.08 means
              "8% above that week's typical fare". The booking-curve trend
              cancels out; only the weekday wobble remains.
           2. Only dates with a FULL 7-day window of sufficient days
              (smoothing_days = 7, so days_left 4-46) and n >= 30 fares.
           3. Per route + class + weekday: median of the indexes across its
              dates (usually 6). vs_week_avg_pct = 100 * (median index - 1).
              A weekday needs >= 4 usable dates to be ranked (each date
              already has >= 30 fares, so >= 120 fares).
           4. Robustness: the same index restricted to days_left 15-46, where
              the curve is flat, so curve shape cannot leak into the index
              (vs_week_avg_pct_15plus).
           5. naive_median_fare (all fares on that weekday, any days_left) is
              kept for reference and for the app, NOT for ranking.
           q5_day_of_week_summary: per class + weekday, the median across
           routes of vs_week_avg_pct, its p25/p75 across routes, and on how
           many routes that weekday is the cheapest.
Caveats  : - Only 7 weeks of travel dates (11 Feb - 31 Mar 2022); each
             weekday rests on ~6 dates per route, so one holiday can move it
             (Holi fell on Fri 18 Mar 2022; Maha Shivaratri on Tue 1 Mar).
           - The centred average is only exactly trend-free for a straight
             line; near the steep part of the curve (days 4-14) there is a
             small curvature bias, hence the 15+ check.
           - Weekday of TRAVEL, not of booking (all fares were seen on the
             same booking day, a Thursday).
============================================================================= */

SET VARIABLE min_cell_size = 30;
SET VARIABLE min_dates = 4;

CREATE OR REPLACE TABLE q5_day_of_week AS
WITH weekdays (travel_weekday, day_order) AS (
    VALUES ('Monday', 1), ('Tuesday', 2), ('Wednesday', 3), ('Thursday', 4),
           ('Friday', 5), ('Saturday', 6), ('Sunday', 7)
),

date_index AS (
    -- One row per route + class + travel date with a full, sufficient window.
    SELECT
        cabin_class,
        route,
        days_left,
        travel_weekday,
        n,
        median_fare / smoothed_7d AS fare_index
    FROM q1_curve_daily
    WHERE is_sufficient
      AND smoothing_days = 7
),

naive AS (
    -- Plain weekday median over ALL fares (any days_left): reference only.
    SELECT
        cabin_class,
        route,
        travel_weekday,
        count(*)          AS n_fares_all,
        median(price_inr) AS naive_median_fare
    FROM fares
    WHERE include_in_analysis
    GROUP BY cabin_class, route, travel_weekday
),

indexed AS (
    SELECT
        cabin_class,
        route,
        travel_weekday,
        count(*)                                           AS n_dates,
        sum(n)                                             AS n_fares,
        min(days_left)                                     AS first_day,
        max(days_left)                                     AS last_day,
        median(fare_index)                                 AS median_index,
        median(fare_index) FILTER (WHERE days_left >= 15)  AS median_index_15plus,
        count(*) FILTER (WHERE days_left >= 15)            AS n_dates_15plus
    FROM date_index
    GROUP BY cabin_class, route, travel_weekday
),

scored AS (
    SELECT
        i.*,
        n_dates >= getvariable('min_dates')                AS is_sufficient,
        round(100 * (median_index - 1), 1)                 AS vs_week_avg_pct,
        CASE WHEN n_dates_15plus >= getvariable('min_dates')
             THEN round(100 * (median_index_15plus - 1), 1)
        END                                                AS vs_week_avg_pct_15plus
    FROM indexed AS i
)

SELECT
    s.cabin_class,
    s.route,
    s.travel_weekday,
    w.day_order,
    s.n_dates,
    s.n_fares,
    s.first_day,
    s.last_day,
    nv.n_fares_all,
    nv.naive_median_fare,
    s.is_sufficient,
    CASE WHEN s.is_sufficient THEN s.vs_week_avg_pct END   AS vs_week_avg_pct,
    s.vs_week_avg_pct_15plus,
    -- 1 = cheapest weekday on this route + class (ties share a rank).
    CASE WHEN s.is_sufficient THEN
        rank() OVER (
            PARTITION BY s.cabin_class, s.route, s.is_sufficient
            ORDER BY s.vs_week_avg_pct
        )
    END                                                    AS rank
FROM scored  AS s
JOIN weekdays AS w  USING (travel_weekday)
JOIN naive    AS nv USING (cabin_class, route, travel_weekday)
ORDER BY s.cabin_class, s.route, w.day_order;


CREATE OR REPLACE TABLE q5_day_of_week_summary AS
SELECT
    cabin_class,
    travel_weekday,
    day_order,
    count(*)                                         AS routes_ranked,
    count(*) FILTER (WHERE rank = 1)                 AS routes_cheapest,
    count(*) FILTER (WHERE rank = 7)                 AS routes_dearest,
    round(median(vs_week_avg_pct), 1)                AS median_vs_week_avg_pct,
    round(quantile_cont(vs_week_avg_pct, 0.25), 1)   AS p25_vs_week_avg_pct,
    round(quantile_cont(vs_week_avg_pct, 0.75), 1)   AS p75_vs_week_avg_pct,
    round(median(vs_week_avg_pct_15plus), 1)         AS median_vs_week_avg_pct_15plus
FROM q5_day_of_week
WHERE is_sufficient
GROUP BY cabin_class, travel_weekday, day_order
ORDER BY cabin_class DESC, day_order;
