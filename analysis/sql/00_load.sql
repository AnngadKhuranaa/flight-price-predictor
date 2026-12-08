/* =============================================================================
00_load.sql — land the three Kaggle CSVs in DuckDB exactly as they are
--------------------------------------------------------------------------------
Question : What is in the raw files, before we touch anything?
Method   : Read economy.csv and business.csv with every column as VARCHAR so no
           value is silently coerced (prices like "5,953", durations like
           "02h 10m" and multi-line stop strings arrive untouched). Kaggle's
           Clean_Dataset.csv is loaded only as a reference for reconciliation
           (21_reconcile.sql); nothing downstream reads from it.
           Each raw row gets `source_row`, its 1-based line position in its file,
           so any staged or cleaned row can be traced back to the CSV.
Caveats  : - Paths are relative to analysis/ (run_sql.py sets the working dir).
             The `**` glob finds the files whether or not they sit inside the
             `archive-2/` folder Kaggle's zip creates; 00 fails loudly if a file
             is missing.
           - Both raw headers start with a UTF-8 BOM; DuckDB's reader strips it,
             so the first column is `date`.
           - `from` and `to` are SQL keywords and must be double-quoted.
           - `source_row` relies on DuckDB preserving file order on read
             (preserve_insertion_order, on by default).
============================================================================= */

-- Raw economy fares: 11 text columns, untouched.
CREATE OR REPLACE TABLE raw_economy AS
SELECT
    row_number() OVER () AS source_row,
    "date",
    airline,
    ch_code,
    num_code,
    dep_time,
    "from",
    time_taken,
    stop,
    arr_time,
    "to",
    price
FROM read_csv('data/raw/**/economy.csv', header = true, all_varchar = true);

-- Raw business fares: same 11 columns.
CREATE OR REPLACE TABLE raw_business AS
SELECT
    row_number() OVER () AS source_row,
    "date",
    airline,
    ch_code,
    num_code,
    dep_time,
    "from",
    time_taken,
    stop,
    arr_time,
    "to",
    price
FROM read_csv('data/raw/**/business.csv', header = true, all_varchar = true);

-- Kaggle's cleaned file, reference only. Its first column has an empty header
-- (a pandas index); DuckDB names it column00 and we keep it as kaggle_row_id.
CREATE OR REPLACE TABLE raw_kaggle_clean AS
SELECT
    column00 AS kaggle_row_id,
    airline,
    flight,
    source_city,
    departure_time,
    stops,
    arrival_time,
    destination_city,
    "class",
    duration,
    days_left,
    price
FROM read_csv('data/raw/**/Clean_Dataset.csv', header = true);
