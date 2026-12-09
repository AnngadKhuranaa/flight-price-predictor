/* =============================================================================
30_booking_curve.sql — Q1: how far ahead should you book?
--------------------------------------------------------------------------------
Question : For each route and cabin class: the median fare by days left, the
           cheapest booking window, how much it saves vs booking in the last
           3 days, and where the steepest price jump happens.
Method   : All comparisons within route + cabin class, on include_in_analysis
           rows. Price outliers stay in (medians barely move; see 20_clean).
           1. q1_curve_daily — median, p25, p75 and n per days_left (1-49).
              A day is "sufficient" when n >= 30 (SPEC 7). Insufficient days are
              kept in the table but ignored by every step below.
           2. Smoothing. Each days_left value is ONE travel date and therefore
              ONE weekday (single scrape on 10 Feb 2022), so the raw curve has
              weekend spikes. smoothed_7d = mean of the daily medians in a
              centred 7-day window (days_left +/- 3). A full window holds each
              weekday exactly once, which cancels the weekday effect. Windows
              are truncated at the edges (days 1-3 and 47-49 average 4-6 days).
           3. BEST BOOKING WINDOW (the rule):
              a. candidates = sufficient days with days_left >= 4, so the
                 window never overlaps the last-minute baseline (days 1-3);
              b. floor = the lowest smoothed_7d among the candidates;
              c. a day is "near the floor" when smoothed_7d <= floor * (1 + t),
                 with tolerance t = 10% (variable best_window_tolerance);
              d. the best window = the contiguous run of near-floor days that
                 contains the floor day (gaps-and-islands with row_number).
              Why 10%: beyond ~day 20 the economy curve is a plateau that still
              wobbles 5-8% week to week. At 5% that wobble splits the plateau
              and most windows shrink to days ~40-49, although day ~25 costs
              about the same. 10% of an economy floor is ~₹400-600, small next
              to typical savings of several thousand. q1_window_sensitivity
              shows the windows at 5%, 10% and 15%.
           4. q1_best_window — pooled median/p25/p75/n of ALL fares inside the
              window vs pooled fares on days 1-3. Savings = last-minute median
              minus best-window median; savings_pct is relative to the
              last-minute median ("save X% vs booking in the last 3 days").
           5. q1_steepest_jump — the largest week-over-week rise as departure
              approaches: median at days_left d vs d + 7. Comparing the same
              weekday a week apart keeps the weekday effect out of the jump.
Caveats  : - Cross-section, not a tracked fare: day 5 and day 40 are DIFFERENT
             travel dates seen on the same scrape day. "Book 30 days ahead" is
             read as "fares for dates 30 days out were lower".
           - Data stops at 49 days, so a window ending at 49 means "49 or more
             days ahead, as far as we can see".
           - Holidays inside Feb-Mar 2022 (e.g. Holi, 18 Mar) are not modelled.
============================================================================= */

SET VARIABLE best_window_tolerance = 0.10;
SET VARIABLE min_cell_size = 30;

-- 1 + 2. Daily curve with 7-day smoothing --------------------------------------
CREATE OR REPLACE TABLE q1_curve_daily AS
WITH daily AS (
    SELECT
        cabin_class,
        route,
        days_left,
        any_value(travel_weekday)            AS travel_weekday,  -- one per days_left
        count(*)                             AS n,
        median(price_inr)                    AS median_fare,
        quantile_cont(price_inr, 0.25)       AS p25,
        quantile_cont(price_inr, 0.75)       AS p75
    FROM fares
    WHERE include_in_analysis
    GROUP BY cabin_class, route, days_left
),

smoothed AS (
    -- RANGE (not ROWS) so a missing/insufficient day does not pull in a day
    -- from outside the +/- 3 day span.
    SELECT
        cabin_class,
        route,
        days_left,
        avg(median_fare) OVER (
            PARTITION BY cabin_class, route
            ORDER BY days_left
            RANGE BETWEEN 3 PRECEDING AND 3 FOLLOWING
        )                                    AS smoothed_7d,
        count(*) OVER (
            PARTITION BY cabin_class, route
            ORDER BY days_left
            RANGE BETWEEN 3 PRECEDING AND 3 FOLLOWING
        )                                    AS smoothing_days
    FROM daily
    WHERE n >= getvariable('min_cell_size')
)

SELECT
    d.cabin_class,
    d.route,
    d.days_left,
    d.travel_weekday,
    d.n,
    d.median_fare,
    d.p25,
    d.p75,
    d.n >= getvariable('min_cell_size')      AS is_sufficient,
    round(s.smoothed_7d, 1)                  AS smoothed_7d,
    s.smoothing_days
FROM daily AS d
LEFT JOIN smoothed AS s USING (cabin_class, route, days_left)
ORDER BY d.cabin_class, d.route, d.days_left;


-- 3. Best window at several tolerances (sensitivity) ---------------------------
CREATE OR REPLACE TABLE q1_window_sensitivity AS
WITH tolerances (tolerance) AS (
    VALUES (0.05), (0.10), (0.15)
),

candidates AS (
    SELECT cabin_class, route, days_left, smoothed_7d
    FROM q1_curve_daily
    WHERE is_sufficient AND days_left >= 4
),

with_floor AS (
    SELECT
        c.cabin_class,
        c.route,
        c.days_left,
        c.smoothed_7d,
        t.tolerance,
        min(c.smoothed_7d) OVER w                  AS floor_fare,
        arg_min(c.days_left, c.smoothed_7d) OVER w AS floor_day
    FROM candidates AS c
    CROSS JOIN tolerances AS t
    WINDOW w AS (PARTITION BY t.tolerance, c.cabin_class, c.route)
),

near_floor AS (
    SELECT
        *,
        smoothed_7d <= floor_fare * (1 + tolerance) AS is_near_floor
    FROM with_floor
),

islands AS (
    -- Gaps and islands: consecutive near-floor days share the same
    -- (days_left - row_number) value.
    SELECT
        *,
        days_left - row_number() OVER (
            PARTITION BY tolerance, cabin_class, route, is_near_floor
            ORDER BY days_left
        ) AS island_id
    FROM near_floor
    WHERE is_near_floor
)

SELECT
    cabin_class,
    route,
    tolerance,
    min(days_left)              AS from_day,
    max(days_left)              AS to_day,
    max(days_left) - min(days_left) + 1 AS window_days,
    any_value(floor_day)        AS floor_day,
    round(any_value(floor_fare)) AS floor_fare_smoothed
FROM islands
GROUP BY cabin_class, route, tolerance, island_id
-- keep only the island that contains the floor day
HAVING any_value(floor_day) BETWEEN min(days_left) AND max(days_left)
ORDER BY cabin_class, route, tolerance;


-- 4. Best window vs last minute -------------------------------------------------
CREATE OR REPLACE TABLE q1_best_window AS
WITH best AS (
    SELECT cabin_class, route, from_day, to_day, window_days, floor_day
    FROM q1_window_sensitivity
    WHERE tolerance = getvariable('best_window_tolerance')
),

periods AS (
    -- Label every fare as best-window, last-minute (days 1-3) or neither.
    SELECT
        f.cabin_class,
        f.route,
        f.price_inr,
        CASE
            WHEN f.days_left BETWEEN b.from_day AND b.to_day THEN 'best'
            WHEN f.days_left <= 3                            THEN 'last_minute'
        END AS period
    FROM fares AS f
    JOIN best AS b USING (cabin_class, route)
    WHERE f.include_in_analysis
),

period_stats AS (
    SELECT
        cabin_class,
        route,
        median(price_inr)       FILTER (WHERE period = 'best')        AS median_best,
        quantile_cont(price_inr, 0.25) FILTER (WHERE period = 'best') AS p25_best,
        quantile_cont(price_inr, 0.75) FILTER (WHERE period = 'best') AS p75_best,
        count(*)                FILTER (WHERE period = 'best')        AS n_best,
        median(price_inr)       FILTER (WHERE period = 'last_minute') AS median_last_minute,
        quantile_cont(price_inr, 0.25) FILTER (WHERE period = 'last_minute') AS p25_last_minute,
        quantile_cont(price_inr, 0.75) FILTER (WHERE period = 'last_minute') AS p75_last_minute,
        count(*)                FILTER (WHERE period = 'last_minute') AS n_last_minute
    FROM periods
    GROUP BY cabin_class, route
)

SELECT
    b.cabin_class,
    b.route,
    b.from_day,
    b.to_day,
    b.window_days,
    b.floor_day,
    getvariable('best_window_tolerance')                  AS tolerance,
    s.median_best,
    s.p25_best,
    s.p75_best,
    s.n_best,
    s.median_last_minute,
    s.p25_last_minute,
    s.p75_last_minute,
    s.n_last_minute,
    s.median_last_minute - s.median_best                  AS savings_rupees,
    round(100.0 * (s.median_last_minute - s.median_best)
          / s.median_last_minute, 1)                      AS savings_pct,
    (s.n_best >= getvariable('min_cell_size')
     AND s.n_last_minute >= getvariable('min_cell_size')) AS is_sufficient,
    -- Crude separation check: do the two middle-50% ranges overlap?
    s.p75_best >= s.p25_last_minute                       AS iqr_overlap
FROM best AS b
JOIN period_stats AS s USING (cabin_class, route)
ORDER BY b.cabin_class, b.route;


-- 5. Steepest week-over-week jump ----------------------------------------------
CREATE OR REPLACE TABLE q1_steepest_jump AS
WITH week_pairs AS (
    SELECT
        cabin_class,
        route,
        days_left                                       AS to_day,    -- later booking
        lead(days_left, 7) OVER w                       AS from_day,  -- a week earlier
        median_fare                                     AS fare_to,
        lead(median_fare, 7) OVER w                     AS fare_from
    FROM q1_curve_daily
    WHERE is_sufficient
    WINDOW w AS (PARTITION BY cabin_class, route ORDER BY days_left)
),

ranked AS (
    SELECT
        *,
        fare_to - fare_from                             AS jump_rupees,
        round(100.0 * (fare_to - fare_from) / fare_from, 1) AS jump_pct,
        row_number() OVER (
            PARTITION BY cabin_class, route
            ORDER BY (fare_to - fare_from) / fare_from DESC
        )                                               AS jump_rank
    FROM week_pairs
    -- lead(…, 7) skips over insufficient days, so insist on exactly 7 days apart
    WHERE from_day = to_day + 7
)

SELECT
    cabin_class,
    route,
    from_day,
    to_day,
    fare_from,
    fare_to,
    jump_rupees,
    jump_pct
FROM ranked
WHERE jump_rank = 1
ORDER BY cabin_class, route;


-- Curve with the best window flagged (for charts, Tableau and the JSON export) -
CREATE OR REPLACE VIEW q1_booking_curve AS
SELECT
    c.cabin_class,
    c.route,
    c.days_left,
    c.travel_weekday,
    c.n,
    c.median_fare,
    c.p25,
    c.p75,
    c.is_sufficient,
    c.smoothed_7d,
    c.days_left BETWEEN b.from_day AND b.to_day AS in_best_window
FROM q1_curve_daily AS c
LEFT JOIN q1_best_window AS b USING (cabin_class, route)
ORDER BY c.cabin_class, c.route, c.days_left;
