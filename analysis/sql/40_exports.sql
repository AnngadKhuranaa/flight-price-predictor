/* =============================================================================
40_exports.sql — the JSON data contract (SPEC section 10) as export_* tables
--------------------------------------------------------------------------------
Question : Exactly what does the web app get for each route + class, and for
           the national pages (home insights, "What drives fares")?
Method   : One export_* table per JSON section. src/export_json.py only
           reshapes these rows into JSON and writes the plain-English wording;
           every number and every yes/no rule is decided here.
           Coverage rules (SPEC 7: mark, never omit silently):
           1. The universe is every directed pair of the 6 cities x both
              classes (30 x 2 = 60), built from the city list rather than from
              the fares, so a route + class with no fares would still appear.
           2. A route + class gets its own JSON file when its answer card can
              be filled: the best window and the last 3 days both have >= 30
              fares (q1_best_window.is_sufficient). The rest stay in
              routes.json with available = false and a reason code.
           3. Fixed dimensions are exported as FULL grids: days left 1-49,
              6 departure slots, 3 stop groups, 7 weekdays. A level with no
              fares gets n = 0. Airlines are listed when they sell at least one
              fare on the route + class (an airline that does not fly a route
              is not a missing cell).
           4. A cell with n < 30 keeps its n, but its fare statistics, rank and
              comparisons are NULL and sufficient = false. The app then cannot
              show an unreliable number by mistake; it shows "not enough data".
              Weekday cells follow 34_day_of_week: >= 4 travel dates, each
              with >= 30 fares.
           5. Confidence of the answer card (route + class):
                high   = the best window is cheaper AND the middle 50% of
                         best-window fares and of last-minute fares do not
                         overlap (q1_best_window.iqr_overlap = false);
                medium = cheaper, but those middle-50% ranges overlap;
                low    = the best window is not cheaper than the last 3 days.
           6. Fares are whole rupees. Savings are computed from the ROUNDED
              medians, so the card's arithmetic adds up exactly
              (last-minute - best = savings).
           7. Weekday: the app gets the detrended "% vs a typical day in the
              same week" from 34_day_of_week, NOT the plain weekday median.
              With one scrape, Friday's travel dates include day 1 (the
              dearest), so a plain weekday median mostly measures the booking
              curve.
           8. Insights: each national headline is computed from the same
              export tables the route files use, so the home page and the
              route pages cannot disagree.
Caveats  : - Inherits every caveat of 30_ to 37_ (one scrape, 2022 airlines,
             cross-section not a tracked fare).
           - Needs `make analysis` (q1-q7 tables) and `make model` (q8 tables)
             to have run first; src/export_json.py checks this.
============================================================================= */

SET VARIABLE min_cell_size = 30;
SET VARIABLE last_day = 49;        -- the data covers days_left 1-49

-- Rule 4 as two helpers: a statistic is shown only when its cell is sufficient.
CREATE OR REPLACE TEMP MACRO fare_if_sufficient(ok, fare) AS
    CASE WHEN ok THEN round(fare)::INTEGER END;
CREATE OR REPLACE TEMP MACRO value_if_sufficient(ok, val) AS
    CASE WHEN ok THEN val END;


-- 0. Metadata shared by every file -------------------------------------------
CREATE OR REPLACE TABLE export_meta AS
SELECT
    getvariable('min_cell_size')::INTEGER        AS min_sample,
    min(travel_date - days_left)                 AS scraped_on,
    count(DISTINCT travel_date - days_left)      AS scrape_days,   -- expected 1
    min(travel_date)                             AS first_travel_date,
    max(travel_date)                             AS last_travel_date,
    count(*)                                     AS n_fares
FROM fares
WHERE include_in_analysis;


-- 1. Route + class universe (rules 1-2) -> routes.json ------------------------
CREATE OR REPLACE TABLE export_route_classes AS
WITH cities AS (
    SELECT DISTINCT source_code AS code, source_city AS city
    FROM fares
),

city_pairs AS (
    -- Every directed pair of different cities: 6 x 5 = 30 routes.
    SELECT
        o.code || '-' || d.code AS route,
        o.code                  AS from_code,
        o.city                  AS from_city,
        d.code                  AS to_code,
        d.city                  AS to_city
    FROM cities AS o
    CROSS JOIN cities AS d
    WHERE o.code <> d.code
),

classes (cabin_class, class_slug, class_order) AS (
    VALUES ('Economy', 'economy', 1), ('Business', 'business', 2)
),

fare_counts AS (
    SELECT route, cabin_class, count(*) AS n_fares
    FROM fares
    WHERE include_in_analysis
    GROUP BY route, cabin_class
)

SELECT
    p.route,
    p.from_code,
    p.from_city,
    p.to_code,
    p.to_city,
    c.cabin_class,
    c.class_slug,
    c.class_order,
    coalesce(fc.n_fares, 0)                      AS n_fares,
    coalesce(b.is_sufficient, false)             AS available,
    CASE
        WHEN fc.n_fares IS NULL  THEN 'no_fares'
        WHEN b.route IS NULL     THEN 'no_best_window'
        WHEN NOT b.is_sufficient THEN 'too_few_fares'
    END                                          AS unavailable_reason,
    CASE WHEN b.is_sufficient
         THEN 'route/' || p.route || '-' || c.class_slug || '.json'
    END                                          AS file_path
FROM city_pairs AS p
CROSS JOIN classes AS c
LEFT JOIN fare_counts    AS fc
       ON fc.route = p.route AND fc.cabin_class = c.cabin_class
LEFT JOIN q1_best_window AS b
       ON b.route = p.route AND b.cabin_class = c.cabin_class
ORDER BY p.from_city, p.to_city, c.class_order;


-- 2. Booking curve: full grid of days 1-49 (rules 3-4) ------------------------
CREATE OR REPLACE TABLE export_curve AS
WITH booking_days AS (
    SELECT range::INTEGER AS days_left
    FROM range(1, getvariable('last_day') + 1)
)

SELECT
    rc.route,
    rc.cabin_class,
    d.days_left,
    coalesce(c.n, 0)                                  AS n,
    coalesce(c.is_sufficient, false)                  AS sufficient,
    fare_if_sufficient(c.is_sufficient, c.median_fare) AS median,
    fare_if_sufficient(c.is_sufficient, c.p25)         AS p25,
    fare_if_sufficient(c.is_sufficient, c.p75)         AS p75,
    -- 7-day centred mean of daily medians (30_booking_curve); NULL on thin days
    fare_if_sufficient(c.is_sufficient, c.smoothed_7d) AS smoothed,
    d.days_left BETWEEN b.from_day AND b.to_day       AS in_best_window
FROM export_route_classes AS rc
JOIN q1_best_window       AS b
  ON b.route = rc.route AND b.cabin_class = rc.cabin_class
CROSS JOIN booking_days   AS d
LEFT JOIN q1_curve_daily  AS c
       ON c.route = rc.route
      AND c.cabin_class = rc.cabin_class
      AND c.days_left = d.days_left
WHERE rc.available
ORDER BY rc.route, rc.cabin_class, d.days_left;


-- 3. Answer card (rules 5-6) -------------------------------------------------
CREATE OR REPLACE TABLE export_summary AS
WITH rounded AS (
    SELECT
        cabin_class,
        route,
        from_day,
        to_day,
        round(median_best)::INTEGER        AS median_fare_best,
        round(median_last_minute)::INTEGER AS median_fare_last_minute,
        savings_pct,
        n_best,
        n_last_minute,
        iqr_overlap
    FROM q1_best_window
),

thin_days AS (
    -- Booking days with fewer than 30 fares (including days with none),
    -- listed so the caveat can name them.
    SELECT
        route,
        cabin_class,
        coalesce(
            list(days_left ORDER BY days_left) FILTER (WHERE NOT sufficient),
            []::INTEGER[]
        ) AS thin_days
    FROM export_curve
    GROUP BY route, cabin_class
),

airlines_sold AS (
    SELECT route, cabin_class, list(airline ORDER BY airline) AS airlines
    FROM q2_airline_by_route
    GROUP BY route, cabin_class
)

SELECT
    rc.route,
    rc.cabin_class,
    r.from_day,
    r.to_day,
    r.median_fare_best,
    r.median_fare_last_minute,
    r.median_fare_last_minute - r.median_fare_best     AS savings_rupees,
    r.savings_pct,
    CASE
        WHEN r.median_fare_last_minute <= r.median_fare_best THEN 'low'
        WHEN r.iqr_overlap                                   THEN 'medium'
        ELSE                                                      'high'
    END                                                AS confidence,
    rc.n_fares                                         AS sample_size,
    r.n_best,
    r.n_last_minute,
    t.thin_days,
    a.airlines
FROM export_route_classes AS rc
JOIN rounded       AS r USING (route, cabin_class)
JOIN thin_days     AS t USING (route, cabin_class)
JOIN airlines_sold AS a USING (route, cabin_class)
WHERE rc.available
ORDER BY rc.route, rc.cabin_class;


-- 4. Airlines (31_airline_by_route; rule 4) ----------------------------------
CREATE OR REPLACE TABLE export_airlines AS
SELECT
    a.route,
    a.cabin_class,
    a.airline,
    a.n,
    a.is_sufficient                                          AS sufficient,
    fare_if_sufficient(a.is_sufficient, a.median_fare)       AS median,
    fare_if_sufficient(a.is_sufficient, a.p25)               AS p25,
    fare_if_sufficient(a.is_sufficient, a.p75)               AS p75,
    a.rank,                                                  -- NULL when thin
    value_if_sufficient(a.is_sufficient, a.pct_above_cheapest) AS vs_cheapest_pct,
    a.tag,                                                   -- only on ranked rows
    -- Display order: ranked airlines cheapest first, then unranked ones.
    row_number() OVER (
        PARTITION BY a.route, a.cabin_class
        ORDER BY a.rank NULLS LAST, a.median_fare, a.airline
    )                                                        AS sort_order
FROM q2_airline_by_route  AS a
JOIN export_route_classes AS rc USING (route, cabin_class)
WHERE rc.available
ORDER BY a.route, a.cabin_class, sort_order;


-- 5. Departure time: full grid of 6 slots (32_departure_time; rules 3-4) -----
CREATE OR REPLACE TABLE export_departure_times AS
WITH slots AS (
    -- The six slots with their labels and order, as defined in 32_.
    SELECT DISTINCT dep_bucket, bucket_label, bucket_order
    FROM q3_departure_time
)

SELECT
    rc.route,
    rc.cabin_class,
    s.dep_bucket                                       AS bucket,
    s.bucket_label                                     AS label,
    s.bucket_order,
    coalesce(d.n, 0)                                   AS n,
    coalesce(d.is_sufficient, false)                   AS sufficient,
    fare_if_sufficient(d.is_sufficient, d.median_fare) AS median,
    fare_if_sufficient(d.is_sufficient, d.p25)         AS p25,
    fare_if_sufficient(d.is_sufficient, d.p75)         AS p75,
    d.rank,                                            -- NULL when thin
    d.vs_best_pct                                      -- NULL when thin
FROM export_route_classes AS rc
CROSS JOIN slots          AS s
LEFT JOIN q3_departure_time AS d
       ON d.route = rc.route
      AND d.cabin_class = rc.cabin_class
      AND d.dep_bucket = s.dep_bucket
WHERE rc.available
ORDER BY rc.route, rc.cabin_class, s.bucket_order;


-- 6. Stops: full grid of 0 / 1 / 2+ (33_stops; rules 3-4) --------------------
CREATE OR REPLACE TABLE export_stops AS
WITH stop_groups AS (
    SELECT DISTINCT stops, stops_label
    FROM q4_stops
)

SELECT
    rc.route,
    rc.cabin_class,
    g.stops,
    g.stops_label                                              AS label,
    coalesce(s.n, 0)                                           AS n,
    coalesce(s.is_sufficient, false)                           AS sufficient,
    fare_if_sufficient(s.is_sufficient, s.median_fare)         AS median,
    fare_if_sufficient(s.is_sufficient, s.p25)                 AS p25,
    fare_if_sufficient(s.is_sufficient, s.p75)                 AS p75,
    value_if_sufficient(s.is_sufficient, s.median_hours)       AS median_hours,
    fare_if_sufficient(s.is_sufficient, s.median_fare_per_hour) AS median_per_hour,
    s.vs_nonstop_pct          -- NULL for non-stop itself and when either side is thin
FROM export_route_classes AS rc
CROSS JOIN stop_groups    AS g
LEFT JOIN q4_stops        AS s
       ON s.route = rc.route
      AND s.cabin_class = rc.cabin_class
      AND s.stops = g.stops
WHERE rc.available
ORDER BY rc.route, rc.cabin_class, g.stops;


-- 7. Day of week: full grid of 7 days (34_day_of_week; rules 3, 4, 7) --------
CREATE OR REPLACE TABLE export_days_of_week AS
WITH weekdays AS (
    SELECT DISTINCT travel_weekday, day_order
    FROM q5_day_of_week
)

SELECT
    rc.route,
    rc.cabin_class,
    w.travel_weekday                   AS day,
    w.day_order,
    coalesce(q.n_fares, 0)::BIGINT     AS n,        -- fares behind the index
    coalesce(q.n_dates, 0)             AS n_dates,  -- travel dates behind it
    coalesce(q.is_sufficient, false)   AS sufficient,
    q.vs_week_avg_pct,                 -- NULL when thin
    q.rank                             -- NULL when thin
FROM export_route_classes AS rc
CROSS JOIN weekdays       AS w
LEFT JOIN q5_day_of_week  AS q
       ON q.route = rc.route
      AND q.cabin_class = rc.cabin_class
      AND q.travel_weekday = w.travel_weekday
WHERE rc.available
ORDER BY rc.route, rc.cabin_class, w.day_order;


-- 8. National headline facts for insights.json (rule 8) -----------------------
-- One wide row; each CTE is one headline and prefixes its columns with it.
CREATE OR REPLACE TABLE export_insight_facts AS
WITH book_ahead AS (
    -- Economy: how much the best window saves vs the last 3 days.
    SELECT
        count(*)                                     AS book_routes,
        count(*) FILTER (WHERE confidence = 'high')  AS book_routes_clear,
        median(savings_pct)                          AS book_median_savings_pct,
        median(savings_rupees)                       AS book_median_savings_rupees,
        median(from_day)                             AS book_median_window_start,
        sum(sample_size)                             AS book_fares
    FROM export_summary
    WHERE cabin_class = 'Economy'
),

economy_jumps AS (
    SELECT j.to_day, j.jump_pct, j.jump_rupees
    FROM q1_steepest_jump AS j
    JOIN export_summary   AS s USING (route, cabin_class)
    WHERE j.cabin_class = 'Economy'
),

jump AS (
    -- Economy: where the steepest week-on-week rise lands. "Near typical" =
    -- within 1 day of the median landing day.
    SELECT
        count(*)                                                AS jump_routes,
        any_value(t.typical_to_day)                             AS jump_typical_to_day,
        count(*) FILTER (WHERE abs(j.to_day - t.typical_to_day) <= 1)
                                                                AS jump_routes_near_typical,
        median(j.jump_pct)                                      AS jump_median_pct,
        median(j.jump_rupees)                                   AS jump_median_rupees
    FROM economy_jumps AS j
    CROSS JOIN (SELECT quantile_disc(to_day, 0.5) AS typical_to_day FROM economy_jumps) AS t
),

stops AS (
    -- Economy: 1 stop vs non-stop on the same route.
    SELECT
        count(*) FILTER (WHERE vs_nonstop_pct IS NOT NULL)  AS stops_routes_compared,
        count(*) FILTER (WHERE vs_nonstop_pct > 0)          AS stops_routes_nonstop_cheaper,
        median(vs_nonstop_pct)                              AS stops_median_one_stop_pct
    FROM export_stops
    WHERE cabin_class = 'Economy' AND stops = 1
),

slot_stats AS (
    SELECT
        bucket,
        label,
        count(*) FILTER (WHERE sufficient)   AS routes_ranked,
        count(*) FILTER (WHERE rank = 1)     AS routes_cheapest,
        median(vs_best_pct)                  AS median_vs_best_pct
    FROM export_departure_times
    WHERE cabin_class = 'Economy'
    GROUP BY bucket, label
),

dearest_slot AS (
    -- Economy: the slot furthest above the cheapest slot on the same route,
    -- among slots that can be ranked on every route.
    SELECT
        arg_max(label, median_vs_best_pct)            AS slot_label,
        arg_max(routes_ranked, median_vs_best_pct)    AS slot_routes_ranked,
        arg_max(routes_cheapest, median_vs_best_pct)  AS slot_routes_cheapest,
        max(median_vs_best_pct)                       AS slot_median_vs_best_pct
    FROM slot_stats
    WHERE routes_ranked = (SELECT count(*) FROM export_summary WHERE cabin_class = 'Economy')
),

business AS (
    -- Business vs economy: does booking early matter as much?
    SELECT
        count(*)                                           AS biz_routes,
        count(*) FILTER (WHERE b.confidence = 'high')      AS biz_routes_clear,
        count(*) FILTER (WHERE b.confidence = 'low')       AS biz_routes_no_saving,
        count(*) FILTER (WHERE b.savings_pct < e.savings_pct)
                                                           AS biz_routes_smaller_than_economy,
        median(b.savings_pct)                              AS biz_median_savings_pct,
        median(b.savings_rupees)                           AS biz_median_savings_rupees,
        sum(b.sample_size)                                 AS biz_fares
    FROM export_summary      AS b
    LEFT JOIN export_summary AS e
           ON e.route = b.route AND e.cabin_class = 'Economy'
    WHERE b.cabin_class = 'Business'
)

SELECT
    ba.book_routes, ba.book_routes_clear, ba.book_median_savings_pct,
    ba.book_median_savings_rupees, ba.book_median_window_start, ba.book_fares,
    j.jump_routes, j.jump_typical_to_day, j.jump_routes_near_typical,
    j.jump_median_pct, j.jump_median_rupees,
    st.stops_routes_compared, st.stops_routes_nonstop_cheaper, st.stops_median_one_stop_pct,
    ds.slot_label, ds.slot_routes_ranked, ds.slot_routes_cheapest, ds.slot_median_vs_best_pct,
    bz.biz_routes, bz.biz_routes_clear, bz.biz_routes_no_saving,
    bz.biz_routes_smaller_than_economy, bz.biz_median_savings_pct,
    bz.biz_median_savings_rupees, bz.biz_fares
FROM book_ahead AS ba, jump AS j, stops AS st, dearest_slot AS ds, business AS bz;


-- 9. Regression effects for model.json (src/model.py; rule 4) -----------------
-- Main economy / business models for every factor except weekday; weekday from
-- the companion models (smooth days-left curve, see model.py decision 2).
CREATE OR REPLACE TABLE export_model_effects AS
WITH picked AS (
    SELECT
        replace(model, '_weekday', '')  AS model_id,
        model                           AS source_model,
        factor,
        level,
        label,
        baseline_label,
        is_baseline,
        n,
        is_sufficient,
        pct_effect,
        pct_ci_low,
        pct_ci_high,
        rupees_at_median,
        ci_excludes_zero,
        spec_min_pct,
        spec_max_pct
    FROM q8_model_effects
    WHERE (model IN ('economy', 'business') AND factor <> 'weekday')
       OR (model IN ('economy_weekday', 'business_weekday') AND factor = 'weekday')
),

factor_order (factor, factor_order) AS (
    -- Biggest drivers first; route (29 levels) last.
    VALUES ('days_left', 1), ('airline', 2), ('stops', 3),
           ('departure_time', 4), ('weekday', 5), ('route', 6)
),

natural_order AS (
    -- Ordered factors keep their natural order (time of day, weekday).
    SELECT DISTINCT dep_bucket AS level, bucket_order AS natural_order FROM q3_departure_time
    UNION ALL
    SELECT DISTINCT travel_weekday, day_order FROM q5_day_of_week
)

SELECT
    p.model_id,
    p.source_model,
    p.factor,
    f.factor_order,
    p.level,
    p.label,
    p.baseline_label,
    p.is_baseline,
    -- Level order: natural order for time slots and weekdays, label order for
    -- days-left buckets and stops ('01-03' < '04-07', '0' < '1' < '2+'),
    -- cheapest first for airline and route.
    row_number() OVER (
        PARTITION BY p.model_id, p.factor
        ORDER BY n.natural_order NULLS LAST,
                 CASE WHEN p.factor IN ('days_left', 'stops') THEN p.level END,
                 p.pct_effect,
                 p.label
    )                                                        AS level_order,
    p.n,
    p.is_sufficient                                          AS sufficient,
    value_if_sufficient(p.is_sufficient, p.pct_effect)       AS pct,
    value_if_sufficient(p.is_sufficient, p.pct_ci_low)       AS ci_low,
    value_if_sufficient(p.is_sufficient, p.pct_ci_high)      AS ci_high,
    value_if_sufficient(p.is_sufficient, p.rupees_at_median)::INTEGER AS rupees,
    p.is_sufficient AND p.ci_excludes_zero                   AS significant,
    p.spec_min_pct,
    p.spec_max_pct
FROM picked             AS p
JOIN factor_order       AS f USING (factor)
LEFT JOIN natural_order AS n
       ON n.level = p.level AND p.factor IN ('departure_time', 'weekday')
ORDER BY p.model_id, f.factor_order, level_order;


CREATE OR REPLACE TABLE export_model_fit AS
WITH model_fare AS (
    SELECT model, any_value(median_fare) AS median_fare
    FROM q8_model_effects
    GROUP BY model
),

weekday_held AS (
    -- Robustness check from model.py: the last-minute effect once weekday is
    -- held constant with a smooth days-left curve.
    SELECT model, main_value, alt_value
    FROM q8_model_robustness
    WHERE "check" LIKE 'Last-minute effect with a smooth days-left curve%'
)

SELECT
    f.model                     AS model_id,
    f.cabin_class,
    f.n,
    f.r2,
    f.holdout_r2,
    f.median_abs_pct_error,
    round(m.median_fare)::INTEGER AS median_fare,
    w.main_value                AS last_minute_pct,
    w.alt_value                 AS last_minute_pct_weekday_held
FROM q8_model_fit     AS f
JOIN model_fare       AS m USING (model)
LEFT JOIN weekday_held AS w USING (model)
WHERE f.model IN ('economy', 'business')
ORDER BY f.model DESC;   -- economy first


-- Business vs economy from the pooled model, as a multiple and in ₹ at the
-- economy median fare (a % of the pooled median would mix both classes).
CREATE OR REPLACE TABLE export_model_class_gap AS
SELECT
    p.pct_effect                                        AS pct,
    p.pct_ci_low                                        AS ci_low,
    p.pct_ci_high                                       AS ci_high,
    round(1 + p.pct_effect / 100, 1)                    AS times,
    round(1 + p.pct_ci_low / 100, 1)                    AS times_low,
    round(1 + p.pct_ci_high / 100, 1)                   AS times_high,
    e.median_fare                                       AS economy_median_fare,
    round(e.median_fare * p.pct_effect / 100)::INTEGER  AS rupees_at_economy_median,
    f.n
FROM q8_model_effects AS p
JOIN export_model_fit AS e ON e.model_id = 'economy'
JOIN q8_model_fit     AS f ON f.model = 'pooled'
WHERE p.model = 'pooled'
  AND p.factor = 'class'
  AND NOT p.is_baseline;
