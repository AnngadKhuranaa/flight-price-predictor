/* =============================================================================
32_departure_time.sql — Q3: what time of day is cheapest to fly?
--------------------------------------------------------------------------------
Question : On the same route and class, which departure time-of-day bucket has
           the lowest typical fare, and how much more do the others cost?
Method   : Within route + cabin class, include_in_analysis rows.
           Buckets are Kaggle's six, rebuilt from exact departure times in
           10_staging.sql (upper bounds inclusive):
             Late_Night 00:00-04:00, Early_Morning 04:01-08:00,
             Morning 08:01-12:00, Afternoon 12:01-16:00,
             Evening 16:01-20:00, Night 20:01-23:59.
           Per bucket: median, p25, p75, n. Buckets with n >= 30 are ranked by
           median (ties share a rank); vs_best_pct = how much higher the
           bucket's median is than the cheapest bucket's, in %.
           Buckets with n < 30 are kept but unranked ("not enough data").
Caveats  : - Late_Night has very few departures (1,306 fares in total); it is
             ranked on only the routes where it reaches 30 fares.
           - A bucket mixes airlines and stops; an evening bucket full of
             low-cost non-stops will look cheap partly for that reason.
           - Departure time only; arrival time is not considered.
============================================================================= */

SET VARIABLE min_cell_size = 30;

CREATE OR REPLACE TABLE q3_departure_time AS
WITH bucket_order (dep_bucket, bucket_order, bucket_label) AS (
    VALUES ('Late_Night',    1, 'Late night (00:00-04:00)'),
           ('Early_Morning', 2, 'Early morning (04:01-08:00)'),
           ('Morning',       3, 'Morning (08:01-12:00)'),
           ('Afternoon',     4, 'Afternoon (12:01-16:00)'),
           ('Evening',       5, 'Evening (16:01-20:00)'),
           ('Night',         6, 'Night (20:01-23:59)')
),

stats AS (
    SELECT
        cabin_class,
        route,
        dep_bucket,
        count(*)                       AS n,
        median(price_inr)              AS median_fare,
        quantile_cont(price_inr, 0.25) AS p25,
        quantile_cont(price_inr, 0.75) AS p75
    FROM fares
    WHERE include_in_analysis
    GROUP BY cabin_class, route, dep_bucket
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
        ) AS best_median
    FROM stats
)

SELECT
    r.cabin_class,
    r.route,
    r.dep_bucket,
    b.bucket_label,
    b.bucket_order,
    r.n,
    r.median_fare,
    r.p25,
    r.p75,
    r.is_sufficient,
    r.rank,
    CASE WHEN r.is_sufficient THEN
        round(100.0 * (r.median_fare - r.best_median) / r.best_median, 1)
    END AS vs_best_pct
FROM ranked AS r
JOIN bucket_order AS b USING (dep_bucket)
ORDER BY r.cabin_class, r.route, b.bucket_order;
