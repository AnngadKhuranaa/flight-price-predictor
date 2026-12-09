/* =============================================================================
33_stops.sql — Q4: does a connecting flight really save money?
--------------------------------------------------------------------------------
Question : On the same route and class, how do non-stop, 1-stop and 2+-stop
           fares compare, in total and per hour of travel?
Method   : Within route + cabin class, include_in_analysis rows.
           1. q4_stops — per stop count: median, p25, p75, n, median travel
              time, and median fare per hour (median of price / hours for each
              fare, not median price / median hours). vs_nonstop_pct = how much
              higher (+) or lower (-) the median is than the non-stop median.
              Cells with n < 30 are kept, marked is_sufficient = false, and get
              no comparison.
           2. q4_stops_within_airline — the same non-stop vs 1-stop comparison
              inside each airline on the route. It checks whether a stops gap
              is about stops, or just about WHICH airlines fly non-stop
              (airline mix). Only pairs where both sides have n >= 30.
Caveats  : - Itineraries up to ~50 h are real tickets (see 20_clean). They
             push fare per hour DOWN for connections; the median limits but
             does not remove this.
           - "2" means 2 or more stops (the raw data does not say how many).
           - Fare per hour rewards slow trips; it is a fairness lens, not a
             recommendation to take a longer flight.
============================================================================= */

SET VARIABLE min_cell_size = 30;

CREATE OR REPLACE TABLE q4_stops AS
WITH stats AS (
    SELECT
        cabin_class,
        route,
        stops,
        count(*)                                          AS n,
        median(price_inr)                                 AS median_fare,
        quantile_cont(price_inr, 0.25)                    AS p25,
        quantile_cont(price_inr, 0.75)                    AS p75,
        round(median(duration_min) / 60.0, 2)             AS median_hours,
        round(median(price_inr / (duration_min / 60.0)))  AS median_fare_per_hour
    FROM fares
    WHERE include_in_analysis
    GROUP BY cabin_class, route, stops
),

with_nonstop AS (
    SELECT
        *,
        n >= getvariable('min_cell_size') AS is_sufficient,
        -- Non-stop median on the same route + class, only if it is sufficient.
        max(median_fare) FILTER (
            WHERE stops = 0 AND n >= getvariable('min_cell_size')
        ) OVER (PARTITION BY cabin_class, route) AS nonstop_median
    FROM stats
)

SELECT
    cabin_class,
    route,
    stops,
    CASE stops WHEN 0 THEN 'Non-stop' WHEN 1 THEN '1 stop' ELSE '2+ stops' END
                                     AS stops_label,
    n,
    median_fare,
    p25,
    p75,
    median_hours,
    median_fare_per_hour,
    is_sufficient,
    CASE WHEN is_sufficient AND stops > 0 THEN
        round(100.0 * (median_fare - nonstop_median) / nonstop_median, 1)
    END                              AS vs_nonstop_pct
FROM with_nonstop
ORDER BY cabin_class, route, stops;


CREATE OR REPLACE TABLE q4_stops_within_airline AS
WITH stats AS (
    SELECT
        cabin_class,
        route,
        airline,
        count(*)          FILTER (WHERE stops = 0) AS n_nonstop,
        median(price_inr) FILTER (WHERE stops = 0) AS median_nonstop,
        count(*)          FILTER (WHERE stops = 1) AS n_one_stop,
        median(price_inr) FILTER (WHERE stops = 1) AS median_one_stop
    FROM fares
    WHERE include_in_analysis
    GROUP BY cabin_class, route, airline
)

SELECT
    cabin_class,
    route,
    airline,
    n_nonstop,
    median_nonstop,
    n_one_stop,
    median_one_stop,
    round(100.0 * (median_one_stop - median_nonstop) / median_nonstop, 1)
                                           AS one_stop_vs_nonstop_pct,
    median_nonstop < median_one_stop       AS nonstop_cheaper
FROM stats
WHERE n_nonstop  >= getvariable('min_cell_size')
  AND n_one_stop >= getvariable('min_cell_size')
ORDER BY cabin_class, route, airline;
