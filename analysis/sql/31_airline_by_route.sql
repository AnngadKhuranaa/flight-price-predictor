/* =============================================================================
31_airline_by_route.sql — Q2: which airline is cheapest on my route?
--------------------------------------------------------------------------------
Question : For each route and cabin class: the cheapest airline, how wide the
           price spread between airlines is, and whether the ranking holds
           across booking windows (last minute vs weeks ahead).
Method   : Within route + cabin class, include_in_analysis rows.
           1. q2_airline_by_window — median and n per airline in four booking
              windows: 1-3 (last minute), 4-14, 15-30, 31-49 days left. Airlines
              are ranked by median within each window, only where n >= 30.
           2. q2_airline_by_route — median, p25, p75, n per airline over all
              days. Ranked by median (rank(): exact ties share a rank) among
              airlines with n >= 30; airlines below 30 are kept, unranked.
              Tags (SPEC 10):
                "Usually cheapest" = rank 1 overall AND rank 1 in at least half
                                     of the booking windows it was ranked in;
                "Premium"          = median at least 2x (double) the cheapest airline
                                     on the same route + class.
           3. q2_airline_spread — per route + class: cheapest and priciest
              airline, spread in ₹ and as a ratio, and the ranking-stability
              check: in how many booking windows the overall cheapest airline is
              also cheapest, and the Spearman rank correlation between each
              window's ranking and the overall ranking (averaged).
Caveats  : - "Airline" mixes its non-stop and connecting itineraries on the
             route; an airline that sells mostly 1-stop trips looks pricier.
           - Business class is only Air India and Vistara, so business is a
             two-airline comparison.
           - Historical: Go First stopped flying in 2023 and Vistara merged into
             Air India in 2024.
============================================================================= */

SET VARIABLE min_cell_size = 30;

-- 1. Airline ranks within each booking window ---------------------------------
CREATE OR REPLACE TABLE q2_airline_by_window AS
WITH windowed AS (
    SELECT
        cabin_class,
        route,
        airline,
        price_inr,
        CASE
            WHEN days_left <= 3  THEN '01-03'
            WHEN days_left <= 14 THEN '04-14'
            WHEN days_left <= 30 THEN '15-30'
            ELSE                      '31-49'
        END AS booking_window
    FROM fares
    WHERE include_in_analysis
),

stats AS (
    SELECT
        cabin_class,
        route,
        booking_window,
        airline,
        count(*)          AS n,
        median(price_inr) AS median_fare
    FROM windowed
    GROUP BY cabin_class, route, booking_window, airline
)

SELECT
    cabin_class,
    route,
    booking_window,
    airline,
    n,
    median_fare,
    n >= getvariable('min_cell_size') AS is_sufficient,
    CASE WHEN n >= getvariable('min_cell_size') THEN
        rank() OVER (
            PARTITION BY cabin_class, route, booking_window,
                         n >= getvariable('min_cell_size')
            ORDER BY median_fare
        )
    END AS window_rank
FROM stats
ORDER BY cabin_class, route, booking_window, median_fare;


-- 2. Airline league table per route + class ------------------------------------
CREATE OR REPLACE TABLE q2_airline_by_route AS
WITH overall AS (
    SELECT
        cabin_class,
        route,
        airline,
        count(*)                       AS n,
        median(price_inr)              AS median_fare,
        quantile_cont(price_inr, 0.25) AS p25,
        quantile_cont(price_inr, 0.75) AS p75
    FROM fares
    WHERE include_in_analysis
    GROUP BY cabin_class, route, airline
),

ranked AS (
    SELECT
        *,
        n >= getvariable('min_cell_size') AS is_sufficient,
        CASE WHEN n >= getvariable('min_cell_size') THEN
            rank() OVER (
                PARTITION BY cabin_class, route, n >= getvariable('min_cell_size')
                ORDER BY median_fare
            )
        END AS rank,
        min(median_fare) FILTER (WHERE n >= getvariable('min_cell_size')) OVER (
            PARTITION BY cabin_class, route
        ) AS cheapest_median
    FROM overall
),

window_wins AS (
    -- How often each airline is cheapest across the booking windows.
    SELECT
        cabin_class,
        route,
        airline,
        count(*) FILTER (WHERE window_rank IS NOT NULL) AS windows_ranked,
        count(*) FILTER (WHERE window_rank = 1)         AS windows_cheapest
    FROM q2_airline_by_window
    GROUP BY cabin_class, route, airline
)

SELECT
    r.cabin_class,
    r.route,
    r.airline,
    r.n,
    r.median_fare,
    r.p25,
    r.p75,
    r.is_sufficient,
    r.rank,
    round(100.0 * (r.median_fare - r.cheapest_median) / r.cheapest_median, 1)
                                                      AS pct_above_cheapest,
    w.windows_ranked,
    w.windows_cheapest,
    CASE
        WHEN r.rank = 1 AND w.windows_cheapest * 2 >= w.windows_ranked
            THEN 'Usually cheapest'
        WHEN r.is_sufficient AND r.median_fare >= 2 * r.cheapest_median
            THEN 'Premium'
    END                                               AS tag
FROM ranked AS r
LEFT JOIN window_wins AS w USING (cabin_class, route, airline)
ORDER BY r.cabin_class, r.route, r.rank NULLS LAST, r.airline;


-- 3. Spread and ranking stability per route + class ----------------------------
CREATE OR REPLACE TABLE q2_airline_spread AS
WITH ranked_airlines AS (
    SELECT cabin_class, route, airline, median_fare, rank
    FROM q2_airline_by_route
    WHERE is_sufficient
),

extremes AS (
    SELECT
        cabin_class,
        route,
        count(*)                                                  AS airlines_ranked,
        string_agg(airline, ' = ' ORDER BY airline) FILTER (WHERE rank = 1)
                                                                  AS cheapest_airline,
        min(median_fare)                                          AS cheapest_median,
        arg_max(airline, median_fare)                             AS priciest_airline,
        max(median_fare)                                          AS priciest_median
    FROM ranked_airlines
    GROUP BY cabin_class, route
),

paired_ranks AS (
    -- Airlines ranked both overall and in a window. The overall rank is
    -- recomputed over just these airlines so both rankings cover the same set
    -- (Spearman = Pearson correlation of the two rank columns).
    SELECT
        w.cabin_class,
        w.route,
        w.booking_window,
        w.window_rank,
        o.rank                                   AS overall_rank,
        rank() OVER (
            PARTITION BY w.cabin_class, w.route, w.booking_window
            ORDER BY o.median_fare
        )                                        AS overall_rank_in_set
    FROM q2_airline_by_window AS w
    JOIN ranked_airlines      AS o USING (cabin_class, route, airline)
    WHERE w.window_rank IS NOT NULL
),

window_check AS (
    -- Per booking window: is an overall-cheapest airline also cheapest there,
    -- and how well does the window's ranking match the overall ranking?
    SELECT
        cabin_class,
        route,
        booking_window,
        bool_or(window_rank = 1 AND overall_rank = 1)  AS cheapest_holds,
        corr(window_rank, overall_rank_in_set)         AS spearman_rho,
        count(*)                                       AS airlines_compared
    FROM paired_ranks
    GROUP BY cabin_class, route, booking_window
),

stability AS (
    SELECT
        cabin_class,
        route,
        count(*)                                 AS windows_compared,
        count(*) FILTER (WHERE cheapest_holds)   AS windows_cheapest_holds,
        -- Spearman needs >= 3 airlines to mean much; NULL for 2-airline business
        round(avg(spearman_rho) FILTER (WHERE airlines_compared >= 3), 2)
                                                 AS mean_spearman_rho
    FROM window_check
    GROUP BY cabin_class, route
)

SELECT
    e.cabin_class,
    e.route,
    e.airlines_ranked,
    e.cheapest_airline,
    e.cheapest_median,
    e.priciest_airline,
    e.priciest_median,
    e.priciest_median - e.cheapest_median                      AS spread_rupees,
    round(e.priciest_median / e.cheapest_median, 2)            AS spread_ratio,
    s.windows_compared,
    s.windows_cheapest_holds,
    s.windows_cheapest_holds = s.windows_compared              AS ranking_holds,
    s.mean_spearman_rho
FROM extremes AS e
JOIN stability AS s USING (cabin_class, route)
ORDER BY e.cabin_class, e.route;
