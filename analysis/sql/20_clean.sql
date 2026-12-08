/* =============================================================================
20_clean.sql — the `fares` table: every staged row plus data-quality flags
--------------------------------------------------------------------------------
Question : Which rows are safe to analyse, and which need care?
Method   : Flag, never delete (SPEC 7). Every staged row is kept; analyses
           filter on `include_in_analysis`.
           1. is_duplicate       Exact copy of an earlier line in the same raw
                                 file (all 11 raw columns identical). The first
                                 copy is kept, later copies flagged.
           2. is_impossible_duration  Any of:
                                 a. duration could not be parsed;
                                 b. dep time + duration does not land on the
                                    arrival clock time;
                                 c. a non-stop flight longer than 5 hours (the
                                    longest metro-to-metro hop is ~3.5 h);
                                 d. a connecting itinerary faster than the
                                    fastest non-stop on the same route.
                                 `duration_issue` says which rule fired.
           3. is_price_outlier   Price outside Q1 - 1.5*IQR .. Q3 + 1.5*IQR
                                 within the same route AND cabin class. Fences
                                 are computed on non-duplicate rows.
                                 `price_outlier_side` = 'low' | 'high'.
           4. is_small_airline   The airline has under 1% of the fares in that
                                 cabin class. The gap is wide, so the exact
                                 cut-off does not matter: Star Air (61 economy
                                 fares, 0.03%) and TruJet (41, 0.02%) vs the
                                 next smallest, SpiceJet (9,011, 4.4%). They
                                 are regional carriers on 2-4 routes with about
                                 one fare per travel date, too thin to compare;
                                 Kaggle also dropped them.
           include_in_analysis = not a duplicate, not an impossible duration,
           not a small airline. Price outliers stay IN: fares are summarised
           with medians, which they barely move, and extreme fares are real
           prices a traveller could pay.
Caveats  : - Duplicates are judged on raw text, so two rows differing only in a
             layover note are not duplicates.
           - Long but consistent itineraries (up to ~50 h) are NOT impossible;
             they are real tickets. Fare-per-hour analyses should treat them
             with care.
           - IQR fences mix all airlines and booking windows on a route, so
             last-minute fares are more likely to be flagged 'high'.
============================================================================= */

CREATE OR REPLACE TABLE fares AS
WITH raw_union AS (
    SELECT 'economy' AS source_file, source_row, "date", airline, ch_code,
           num_code, dep_time, "from", time_taken, stop, arr_time, "to", price
    FROM raw_economy
    UNION ALL
    SELECT 'business' AS source_file, source_row, "date", airline, ch_code,
           num_code, dep_time, "from", time_taken, stop, arr_time, "to", price
    FROM raw_business
),

duplicates AS (
    -- Occurrence number among identical raw lines; > 1 means a repeat.
    SELECT
        source_file,
        source_row,
        row_number() OVER (
            PARTITION BY source_file, "date", airline, ch_code, num_code, dep_time,
                         "from", time_taken, stop, arr_time, "to", price
            ORDER BY source_row
        ) AS copy_number
    FROM raw_union
),

with_dupes AS (
    SELECT
        s.*,
        d.copy_number > 1 AS is_duplicate
    FROM stg_fares AS s
    JOIN duplicates AS d USING (source_file, source_row)
),

fastest_nonstop AS (
    -- Fastest parsed non-stop time per route, any class.
    SELECT route, min(duration_min) AS min_nonstop_min
    FROM with_dupes
    WHERE stops = 0 AND duration_min IS NOT NULL
    GROUP BY route
),

with_duration AS (
    SELECT
        w.*,
        CASE
            WHEN w.duration_min IS NULL OR w.duration_min <= 0
                THEN 'unparsed'
            WHEN (hour(w.dep_time) * 60 + minute(w.dep_time) + w.duration_min) % 1440
                 <> hour(w.arr_time) * 60 + minute(w.arr_time)
                THEN 'clock_mismatch'
            WHEN w.stops = 0 AND w.duration_min > 5 * 60
                THEN 'nonstop_too_long'
            WHEN w.stops > 0 AND w.duration_min < f.min_nonstop_min
                THEN 'connection_faster_than_nonstop'
        END AS duration_issue
    FROM with_dupes AS w
    LEFT JOIN fastest_nonstop AS f USING (route)
),

iqr_fences AS (
    SELECT
        route,
        cabin_class,
        quantile_cont(price_inr, 0.25) AS q1,
        quantile_cont(price_inr, 0.75) AS q3,
        quantile_cont(price_inr, 0.25) - 1.5 * (quantile_cont(price_inr, 0.75) - quantile_cont(price_inr, 0.25)) AS low_fence,
        quantile_cont(price_inr, 0.75) + 1.5 * (quantile_cont(price_inr, 0.75) - quantile_cont(price_inr, 0.25)) AS high_fence
    FROM with_dupes
    WHERE NOT is_duplicate
    GROUP BY route, cabin_class
),

airline_share AS (
    -- Each airline's share of the fares in its cabin class.
    SELECT
        airline,
        cabin_class,
        count(*) * 1.0 / sum(count(*)) OVER (PARTITION BY cabin_class) AS class_share
    FROM with_dupes
    WHERE NOT is_duplicate
    GROUP BY airline, cabin_class
)

SELECT
    w.fare_id,
    w.source_file,
    w.source_row,
    w.cabin_class,
    w.travel_date,
    w.travel_weekday,
    w.days_left,
    w.airline,
    w.airline_code,
    w.flight_code,
    w.source_city,
    w.destination_city,
    w.source_code,
    w.destination_code,
    w.route,
    w.dep_time,
    w.arr_time,
    w.dep_bucket,
    w.arr_bucket,
    w.duration_min,
    w.duration_parse,
    w.stops,
    w.price_inr,
    -- quality flags
    w.is_duplicate,
    w.duration_issue IS NOT NULL                           AS is_impossible_duration,
    w.duration_issue,
    (w.price_inr < i.low_fence OR w.price_inr > i.high_fence) AS is_price_outlier,
    CASE
        WHEN w.price_inr < i.low_fence  THEN 'low'
        WHEN w.price_inr > i.high_fence THEN 'high'
    END                                                    AS price_outlier_side,
    coalesce(sh.class_share, 0) < 0.01                     AS is_small_airline,
    (NOT w.is_duplicate
     AND w.duration_issue IS NULL
     AND coalesce(sh.class_share, 0) >= 0.01)              AS include_in_analysis
FROM with_duration AS w
-- LEFT JOINs so a row with an unmapped city or airline (NULL key) stays in the
-- table and fails the not-null tests instead of silently vanishing.
LEFT JOIN iqr_fences    AS i  USING (route, cabin_class)
LEFT JOIN airline_share AS sh USING (airline, cabin_class)
ORDER BY w.source_file DESC, w.source_row;   -- economy first, then business, file order
