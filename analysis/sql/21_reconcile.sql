/* =============================================================================
21_reconcile.sql — does our pipeline from the RAW files agree with Kaggle's
                   cleaned CSV?
--------------------------------------------------------------------------------
Question : Row for row, do our parsed fares match Kaggle's, and where they
           differ, why?
Method   : Kaggle's file has no id linking it to the raw lines, so rows are
           paired with a multiset join on (class, flight code, source,
           destination, days_left, price, duration in minutes). Identical keys
           are paired in file order via an occurrence number on each side.
           Because days_left, price and duration are IN the key, a complete
           match proves those three parsings agree with Kaggle's. Airline,
           time-of-day buckets and stops are then compared on the paired rows.
           Outputs (tables, read by tests and notes/reconciliation.md):
             recon_row_match        one row per paired or unpaired record
             recon_row_counts       counts per class and why rows differ
             recon_field_agreement  agreement on non-key fields
             recon_price_by_class   price summary, ours vs Kaggle, per class
Caveats  : - Kaggle stores duration as hours rounded to 2 decimals; x 60 and
             rounding recovers the exact minute for every value in range.
           - Where two rows share a full key they are interchangeable for every
             compared field except the buckets/stops; pairing by file order is
             a convention, and the field agreement shows it holds.
============================================================================= */

CREATE OR REPLACE TABLE recon_row_match AS
WITH ours AS (
    SELECT
        fare_id, cabin_class, flight_code, source_city, destination_city,
        days_left, price_inr, duration_min, airline, dep_bucket, arr_bucket,
        stops, is_duplicate, is_small_airline, is_impossible_duration,
        duration_parse, include_in_analysis,
        row_number() OVER (
            PARTITION BY cabin_class, flight_code, source_city, destination_city,
                         days_left, price_inr, duration_min
            ORDER BY source_file DESC, source_row
        ) AS occurrence
    FROM fares
),

kaggle AS (
    SELECT
        kaggle_row_id,
        "class"                                  AS cabin_class,
        flight                                   AS flight_code,
        source_city,
        destination_city,
        days_left::INTEGER                       AS days_left,
        price::INTEGER                           AS price_inr,
        CAST(round(duration * 60) AS INTEGER)    AS duration_min,
        airline                                  AS kaggle_airline,
        departure_time                           AS kaggle_dep_bucket,
        arrival_time                             AS kaggle_arr_bucket,
        CASE stops WHEN 'zero' THEN 0 WHEN 'one' THEN 1 WHEN 'two_or_more' THEN 2 END
                                                 AS kaggle_stops,
        row_number() OVER (
            PARTITION BY "class", flight, source_city, destination_city,
                         days_left, price, CAST(round(duration * 60) AS INTEGER)
            ORDER BY kaggle_row_id
        ) AS occurrence
    FROM raw_kaggle_clean
)

SELECT
    coalesce(o.cabin_class, k.cabin_class)   AS cabin_class,
    o.fare_id,
    k.kaggle_row_id,
    CASE
        WHEN o.fare_id IS NOT NULL AND k.kaggle_row_id IS NOT NULL THEN 'matched'
        WHEN k.kaggle_row_id IS NULL THEN 'ours_only'
        ELSE 'kaggle_only'
    END                                      AS match_status,
    -- Why a row of ours has no Kaggle partner (first reason that applies).
    CASE
        WHEN k.kaggle_row_id IS NOT NULL OR o.fare_id IS NULL THEN NULL
        WHEN o.is_small_airline                         THEN 'small airline (' || o.airline || ')'
        WHEN o.is_duplicate                             THEN 'exact duplicate'
        WHEN o.duration_parse = 'recovered_from_clock'  THEN 'malformed duration (we recovered it)'
        WHEN o.is_impossible_duration                   THEN 'impossible duration'
        ELSE 'unexplained'
    END                                      AS ours_only_reason,
    o.include_in_analysis,
    o.airline, k.kaggle_airline,
    o.dep_bucket, k.kaggle_dep_bucket,
    o.arr_bucket, k.kaggle_arr_bucket,
    o.stops, k.kaggle_stops
FROM ours AS o
FULL OUTER JOIN kaggle AS k
    ON  o.cabin_class      = k.cabin_class
    AND o.flight_code      = k.flight_code
    AND o.source_city      = k.source_city
    AND o.destination_city = k.destination_city
    AND o.days_left        = k.days_left
    AND o.price_inr        = k.price_inr
    AND o.duration_min     = k.duration_min
    AND o.occurrence       = k.occurrence;


CREATE OR REPLACE TABLE recon_row_counts AS
SELECT
    cabin_class,
    count(fare_id)                                                  AS our_rows,
    count(kaggle_row_id)                                            AS kaggle_rows,
    count(*) FILTER (WHERE match_status = 'matched')                AS matched,
    count(*) FILTER (WHERE match_status = 'kaggle_only')            AS kaggle_only,
    count(*) FILTER (WHERE match_status = 'ours_only')              AS ours_only,
    count(*) FILTER (WHERE ours_only_reason LIKE 'small airline%')  AS ours_only_small_airline,
    count(*) FILTER (WHERE ours_only_reason = 'exact duplicate')    AS ours_only_duplicate,
    count(*) FILTER (WHERE ours_only_reason LIKE 'malformed%')      AS ours_only_malformed_duration,
    count(*) FILTER (WHERE ours_only_reason = 'impossible duration') AS ours_only_impossible_duration,
    count(*) FILTER (WHERE ours_only_reason = 'unexplained')        AS ours_only_unexplained,
    count(*) FILTER (WHERE include_in_analysis)                     AS our_analysis_rows
FROM recon_row_match
GROUP BY cabin_class
ORDER BY cabin_class DESC;   -- Economy, Business


CREATE OR REPLACE TABLE recon_field_agreement AS
WITH matched AS (
    SELECT *
    FROM recon_row_match
    WHERE match_status = 'matched'
)
SELECT 'airline' AS field, count(*) AS matched_rows,
       -- Kaggle writes Air_India / GO_FIRST / Indigo; compare spelling-blind.
       count(*) FILTER (WHERE lower(replace(kaggle_airline, '_', ' ')) = lower(airline)) AS agree
FROM matched
UNION ALL
SELECT 'dep_bucket', count(*), count(*) FILTER (WHERE kaggle_dep_bucket = dep_bucket) FROM matched
UNION ALL
SELECT 'arr_bucket', count(*), count(*) FILTER (WHERE kaggle_arr_bucket = arr_bucket) FROM matched
UNION ALL
SELECT 'stops',      count(*), count(*) FILTER (WHERE kaggle_stops = stops)           FROM matched;


CREATE OR REPLACE TABLE recon_price_by_class AS
WITH priced AS (
    SELECT 'Kaggle clean CSV' AS dataset, "class" AS cabin_class, price::INTEGER AS price_inr
    FROM raw_kaggle_clean
    UNION ALL
    SELECT 'Ours: all raw rows', cabin_class, price_inr
    FROM fares
    UNION ALL
    SELECT 'Ours: include_in_analysis', cabin_class, price_inr
    FROM fares
    WHERE include_in_analysis
)
SELECT
    dataset,
    cabin_class,
    count(*)                                   AS n,
    min(price_inr)                             AS min_price,
    quantile_cont(price_inr, 0.25)             AS p25_price,
    median(price_inr)                          AS median_price,
    quantile_cont(price_inr, 0.75)             AS p75_price,
    max(price_inr)                             AS max_price,
    round(avg(price_inr), 1)                   AS mean_price
FROM priced
GROUP BY dataset, cabin_class
ORDER BY cabin_class DESC, dataset;
