/* =============================================================================
35_fair_comparisons.sql — Q6: like-for-like fare comparisons
--------------------------------------------------------------------------------
Question : a) Fare per hour of flight: which routes are dear for the time you
              actually spend in the air?
           b) Business vs economy premium by airline: how many times the
              economy fare does business cost on the same airline and route,
              and does that change with how early you book?
Method   : include_in_analysis rows; minimum 30 fares per cell (SPEC 7).
           a) q6_fare_per_hour — NON-STOP fares only, so duration is pure
              flight time (no layovers, which would reward slow trips; see
              Q4). Per route + class: n, median flight hours, median fare and
              median fare per hour (median of price / hours per fare). Routes
              are ranked within class both by fare and by fare per hour, to
              show how the "dearest route" changes once length is accounted
              for.
           b) q6_class_premium — only Air India and Vistara sell both
              classes. Per airline + route + booking window: business median /
              economy median (premium_x) and the rupee gap. Booking windows
              match Q2 (01-03, 04-14, 15-30, 31-49) plus 'All'. Both sides
              need n >= 30, otherwise premium is NULL and is_sufficient false.
              stops_scope 'Same stops (1 stop)' repeats the 'All'-window
              comparison on 1-stop itineraries only, to check that the
              premium is not just a different stops mix between cabins.
              q6_class_premium_summary: per airline + window + scope, the
              median premium across routes with its p25/p75 across routes.
Caveats  : - Non-stop fare per hour excludes the many routes' connecting
             fares; it describes the flights a time-sensitive traveller takes.
             Business non-stops are thin on short southern hops (BLR-MAA,
             HYD-MAA), which stay unranked.
           - Fare per hour is a fairness lens, not a reason to pick a longer
             route. Fixed costs (airport fees, taxes) would make short hops
             look dear per hour, but in this data flight length explains
             little of it: competition on the route matters more.
           - The class premium compares medians of different flights on the
             same airline and route, not the same seat in two cabins.
============================================================================= */

SET VARIABLE min_cell_size = 30;

-- a) Fare per hour of flight (non-stop only) -----------------------------------
CREATE OR REPLACE TABLE q6_fare_per_hour AS
WITH stats AS (
    SELECT
        cabin_class,
        route,
        count(*)                                          AS n,
        round(median(duration_min) / 60.0, 2)             AS median_flight_hours,
        median(price_inr)                                 AS median_fare,
        round(median(price_inr / (duration_min / 60.0)))  AS median_fare_per_hour
    FROM fares
    WHERE include_in_analysis
      AND stops = 0
    GROUP BY cabin_class, route
),

flagged AS (
    SELECT
        *,
        n >= getvariable('min_cell_size') AS is_sufficient
    FROM stats
)

SELECT
    cabin_class,
    route,
    n,
    median_flight_hours,
    median_fare,
    median_fare_per_hour,
    is_sufficient,
    -- 1 = cheapest; only sufficient routes are ranked.
    CASE WHEN is_sufficient THEN
        rank() OVER (PARTITION BY cabin_class, is_sufficient ORDER BY median_fare)
    END AS rank_by_fare,
    CASE WHEN is_sufficient THEN
        rank() OVER (PARTITION BY cabin_class, is_sufficient ORDER BY median_fare_per_hour)
    END AS rank_by_fare_per_hour
FROM flagged
ORDER BY cabin_class, median_fare_per_hour, route;  -- route breaks ties


-- b) Business vs economy premium by airline ------------------------------------
CREATE OR REPLACE TABLE q6_class_premium AS
WITH both_classes AS (
    -- Airlines that sell business at all (Air India, Vistara).
    SELECT DISTINCT airline
    FROM fares
    WHERE include_in_analysis AND cabin_class = 'Business'
),

windowed AS (
    SELECT
        f.airline,
        f.route,
        f.cabin_class,
        f.stops,
        f.price_inr,
        CASE
            WHEN f.days_left <= 3  THEN '01-03'
            WHEN f.days_left <= 14 THEN '04-14'
            WHEN f.days_left <= 30 THEN '15-30'
            ELSE                        '31-49'
        END AS booking_window
    FROM fares AS f
    JOIN both_classes USING (airline)
    WHERE f.include_in_analysis
),

scoped AS (
    -- Each fare appears in its own window and in 'All'; 1-stop fares also in
    -- the same-stops check (window 'All' only).
    SELECT airline, route, cabin_class, price_inr, booking_window,
           'All itineraries' AS stops_scope
    FROM windowed
    UNION ALL
    SELECT airline, route, cabin_class, price_inr, 'All',
           'All itineraries'
    FROM windowed
    UNION ALL
    SELECT airline, route, cabin_class, price_inr, 'All',
           'Same stops (1 stop)'
    FROM windowed
    WHERE stops = 1
),

stats AS (
    SELECT
        airline,
        route,
        booking_window,
        stops_scope,
        count(*)          FILTER (WHERE cabin_class = 'Economy')  AS n_economy,
        median(price_inr) FILTER (WHERE cabin_class = 'Economy')  AS median_economy,
        count(*)          FILTER (WHERE cabin_class = 'Business') AS n_business,
        median(price_inr) FILTER (WHERE cabin_class = 'Business') AS median_business
    FROM scoped
    GROUP BY airline, route, booking_window, stops_scope
)

SELECT
    airline,
    route,
    booking_window,
    stops_scope,
    n_economy,
    median_economy,
    n_business,
    median_business,
    (n_economy  >= getvariable('min_cell_size')
     AND n_business >= getvariable('min_cell_size'))        AS is_sufficient,
    CASE WHEN n_economy  >= getvariable('min_cell_size')
          AND n_business >= getvariable('min_cell_size') THEN
        round(median_business / median_economy, 2)
    END                                                     AS premium_x,
    CASE WHEN n_economy  >= getvariable('min_cell_size')
          AND n_business >= getvariable('min_cell_size') THEN
        median_business - median_economy
    END                                                     AS premium_rupees
FROM stats
ORDER BY airline, route, stops_scope, booking_window;


CREATE OR REPLACE TABLE q6_class_premium_summary AS
SELECT
    airline,
    booking_window,
    stops_scope,
    count(*)                                  AS routes,
    round(median(premium_x), 1)               AS median_premium_x,
    round(quantile_cont(premium_x, 0.25), 1)  AS p25_premium_x,
    round(quantile_cont(premium_x, 0.75), 1)  AS p75_premium_x,
    round(median(premium_rupees))             AS median_premium_rupees,
    round(median(median_economy))             AS median_economy,
    round(median(median_business))            AS median_business
FROM q6_class_premium
WHERE is_sufficient
GROUP BY airline, booking_window, stops_scope
ORDER BY airline, stops_scope, booking_window;
