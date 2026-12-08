/* =============================================================================
10_staging.sql — parse the raw text into typed, standardised columns
--------------------------------------------------------------------------------
Question : One tidy row per raw fare, with every field in a usable type.
Method   : Built from the RAW economy/business tables (not Kaggle's clean file).
           - travel_date : "11-02-2022" (DD-MM-YYYY) -> DATE, plus weekday.
           - days_left   : travel_date - 2022-02-10. The scrape date is not in
                           the data; it is inferred because the 49 travel dates
                           (11 Feb - 31 Mar 2022) map one-to-one onto Kaggle's
                           days_left 1-49. 21_reconcile.sql confirms every
                           matched row agrees with Kaggle's days_left.
           - dep/arr     : "18:55" -> TIME and Kaggle's six time-of-day buckets.
                           Cut points were recovered by aligning raw and Kaggle
                           rows: each bucket ends ON the hour, inclusive
                           (08:00 = Early_Morning, 08:05 = Morning).
           - duration    : "02h 10m" -> minutes. 4 economy rows (all Go First)
                           are written "1.03h m", which is days.hours: 05:45 ->
                           09:30 next day = 1 day 3h 45m. Their exact minutes are
                           recovered from the clock times and marked
                           duration_parse = 'recovered_from_clock'.
           - stops       : trimmed stop text -> 0, 1 or 2 (2 means "2 or more").
                           The "Via <place>" layover note is dropped.
           - price       : "5,953" -> INTEGER rupees (cast fails loudly if bad).
           - names       : airlines mapped to their brand spelling; cities kept
                           as spelled in the data (Bangalore) plus IATA codes.
Caveats  : - Arrival day is never recorded; next-day arrival is only implied by
             duration.
           - days_left rests on a single inferred scrape date, so each days_left
             value is exactly one travel date (and one weekday).
           - No rows are removed here; quality flags are added in 20_clean.sql.
============================================================================= */

-- Kaggle's time-of-day buckets, by minute of day. Upper bounds are inclusive.
CREATE OR REPLACE MACRO tod_bucket(minute_of_day) AS
    CASE
        WHEN minute_of_day <= 4 * 60  THEN 'Late_Night'      -- 00:00-04:00
        WHEN minute_of_day <= 8 * 60  THEN 'Early_Morning'   -- 04:01-08:00
        WHEN minute_of_day <= 12 * 60 THEN 'Morning'         -- 08:01-12:00
        WHEN minute_of_day <= 16 * 60 THEN 'Afternoon'       -- 12:01-16:00
        WHEN minute_of_day <= 20 * 60 THEN 'Evening'         -- 16:01-20:00
        ELSE 'Night'                                         -- 20:01-23:59
    END;

CREATE OR REPLACE TABLE stg_fares AS
WITH raw_union AS (
    -- Stack both files; the file decides the cabin class.
    SELECT 'economy' AS source_file, 'Economy' AS cabin_class,
           source_row, "date", airline, ch_code, num_code, dep_time, "from",
           time_taken, stop, arr_time, "to", price
    FROM raw_economy
    UNION ALL
    SELECT 'business' AS source_file, 'Business' AS cabin_class,
           source_row, "date", airline, ch_code, num_code, dep_time, "from",
           time_taken, stop, arr_time, "to", price
    FROM raw_business
),

airline_names (raw_name, airline) AS (
    -- Raw spelling (upper-cased, trimmed) -> brand spelling used everywhere.
    VALUES ('AIR INDIA', 'Air India'), ('AIRASIA', 'AirAsia'),
           ('GO FIRST', 'Go First'),   ('INDIGO', 'IndiGo'),
           ('SPICEJET', 'SpiceJet'),   ('VISTARA', 'Vistara'),
           ('STARAIR', 'Star Air'),    ('TRUJET', 'TruJet')
),

city_codes (city, iata) AS (
    VALUES ('Delhi', 'DEL'), ('Mumbai', 'BOM'), ('Bangalore', 'BLR'),
           ('Kolkata', 'CCU'), ('Hyderabad', 'HYD'), ('Chennai', 'MAA')
),

parsed AS (
    SELECT
        r.source_file,
        r.source_row,
        r.cabin_class,
        strptime(trim(r."date"), '%d-%m-%Y')::DATE          AS travel_date,
        upper(trim(r.airline))                              AS airline_key,
        trim(r.ch_code)                                     AS airline_code,
        trim(r.ch_code) || '-' || trim(r.num_code)          AS flight_code,
        trim(r."from")                                      AS source_city,
        trim(r."to")                                        AS destination_city,
        strptime(trim(r.dep_time), '%H:%M')::TIME           AS dep_time,
        strptime(trim(r.arr_time), '%H:%M')::TIME           AS arr_time,
        trim(r.time_taken)                                  AS time_taken_raw,
        lower(trim(r.stop))                                 AS stop_raw,
        CAST(replace(trim(r.price), ',', '') AS INTEGER)    AS price_inr
    FROM raw_union AS r
),

timed AS (
    SELECT
        p.*,
        hour(p.dep_time) * 60 + minute(p.dep_time) AS dep_minute,
        hour(p.arr_time) * 60 + minute(p.arr_time) AS arr_minute,
        -- Clock gap dep -> arr, wrapping past midnight (0-1439 minutes).
        ((hour(p.arr_time) * 60 + minute(p.arr_time))
          - (hour(p.dep_time) * 60 + minute(p.dep_time)) + 1440) % 1440 AS clock_gap_min,
        -- Normal format "02h 10m" (hour sometimes not zero-padded: "7h 20m").
        TRY_CAST(regexp_extract(p.time_taken_raw, '^(\d+)h (\d+)m$', 1) AS INTEGER) AS hm_hours,
        TRY_CAST(regexp_extract(p.time_taken_raw, '^(\d+)h (\d+)m$', 2) AS INTEGER) AS hm_minutes,
        -- Broken format "1.03h m" = days.hours; minutes are missing.
        TRY_CAST(regexp_extract(p.time_taken_raw, '^(\d+)\.(\d{2})h m$', 1) AS INTEGER) AS dh_days,
        TRY_CAST(regexp_extract(p.time_taken_raw, '^(\d+)\.(\d{2})h m$', 2) AS INTEGER) AS dh_hours
    FROM parsed AS p
),

durations AS (
    SELECT
        t.*,
        CASE
            WHEN t.hm_hours IS NOT NULL
                THEN t.hm_hours * 60 + t.hm_minutes
            -- Recover days.hours rows from the clock times, but only when the
            -- clock gap agrees with the hours written in the raw value.
            WHEN t.dh_days IS NOT NULL AND t.clock_gap_min // 60 = t.dh_hours
                THEN t.dh_days * 1440 + t.clock_gap_min
        END AS duration_min,
        CASE
            WHEN t.hm_hours IS NOT NULL THEN 'hours_minutes'
            WHEN t.dh_days IS NOT NULL AND t.clock_gap_min // 60 = t.dh_hours
                THEN 'recovered_from_clock'
            ELSE 'unparsed'
        END AS duration_parse
    FROM timed AS t
)

SELECT
    -- Stable id that points back to the file and line: E-000001, B-000001.
    upper(left(d.source_file, 1)) || '-' || lpad(d.source_row::VARCHAR, 6, '0') AS fare_id,
    d.source_file,
    d.source_row,
    d.cabin_class,
    d.travel_date,
    dayname(d.travel_date)                          AS travel_weekday,
    (d.travel_date - DATE '2022-02-10')::INTEGER    AS days_left,
    a.airline,
    d.airline_code,
    d.flight_code,
    d.source_city,
    d.destination_city,
    sc.iata                                         AS source_code,
    dc.iata                                         AS destination_code,
    sc.iata || '-' || dc.iata                       AS route,
    d.dep_time,
    d.arr_time,
    tod_bucket(d.dep_minute)                        AS dep_bucket,
    tod_bucket(d.arr_minute)                        AS arr_bucket,
    d.duration_min,
    d.duration_parse,
    CASE
        WHEN d.stop_raw LIKE 'non-stop%' THEN 0
        WHEN d.stop_raw LIKE '1-stop%'   THEN 1
        WHEN d.stop_raw LIKE '2+-stop%'  THEN 2
    END                                             AS stops,
    d.price_inr
FROM durations AS d
LEFT JOIN airline_names AS a  ON a.raw_name = d.airline_key
LEFT JOIN city_codes    AS sc ON sc.city    = d.source_city
LEFT JOIN city_codes    AS dc ON dc.city    = d.destination_city;
-- LEFT JOINs on purpose: an unknown airline or city becomes NULL and fails the
-- not-null tests instead of silently dropping the row.
