/* =============================================================================
36_confounding_demo.sql — Q7: how a naive comparison misleads
--------------------------------------------------------------------------------
Question : "Are early-morning flights cheaper than night flights?" answered
           twice: naively over all fares, and fairly within route + class.
Why this pair:
           Every pairwise comparison of airlines, stop counts and departure
           slots was screened, pooled vs within route + class. Airline and
           stops comparisons keep the same direction either way. Early
           morning (04:01-08:00) vs night (20:01-23:59) is the clearest
           reversal (Simpson's paradox), and a question travellers actually
           ask. It was chosen BECAUSE it reverses: it is a teaching example,
           not a claim that night is always cheaper.
Method   : include_in_analysis rows; departure buckets as in 32_departure_time.
           Four levels of the same comparison, in q7_confounding_levels:
           1. Naive: one median per slot over ALL fares (both classes, all
              routes) — what a quick GROUP BY dep_bucket gives.
           2-3. Within class: the same, separately for Economy and Business.
           4. Within route + class: per route + class cell, the two slot
              medians (each n >= 30); we count cells where early morning is
              dearer / cheaper / tied, and take the median % gap across cells.
           diff_pct = (early - night) / night; negative = early morning is
           cheaper.
           q7_class_mix explains the flip: business fares are ~10x economy
           fares, so the slot with the larger business share gets a pooled
           median further up the price ladder, whatever the time of day.
           q7_cells lists every route + class cell (for Tableau / checks).
Caveats  : - Within route + class the gap is small (about 1%), and many cells
             tie: the honest conclusion is "early morning is NOT cheaper", not
             "night is much cheaper".
           - Route + class are not the only confounders (airline, stops and
             booking window also differ by slot); the regression (Q8) holds
             them all constant at once.
============================================================================= */

SET VARIABLE min_cell_size = 30;
SET VARIABLE slot_a = 'Early_Morning';
SET VARIABLE slot_b = 'Night';

CREATE OR REPLACE TABLE q7_cells AS
WITH cell AS (
    SELECT
        cabin_class,
        route,
        count(*)          FILTER (WHERE dep_bucket = getvariable('slot_a')) AS n_early,
        median(price_inr) FILTER (WHERE dep_bucket = getvariable('slot_a')) AS median_early,
        count(*)          FILTER (WHERE dep_bucket = getvariable('slot_b')) AS n_night,
        median(price_inr) FILTER (WHERE dep_bucket = getvariable('slot_b')) AS median_night
    FROM fares
    WHERE include_in_analysis
    GROUP BY cabin_class, route
)

SELECT
    cabin_class,
    route,
    n_early,
    median_early,
    n_night,
    median_night,
    (n_early >= getvariable('min_cell_size')
     AND n_night >= getvariable('min_cell_size'))     AS is_sufficient,
    median_early - median_night                        AS diff_rupees,
    round(100.0 * (median_early - median_night) / median_night, 1) AS diff_pct,
    CASE
        WHEN median_early > median_night THEN 'Early morning dearer'
        WHEN median_early < median_night THEN 'Early morning cheaper'
        ELSE 'Tie'
    END                                                AS outcome
FROM cell
ORDER BY cabin_class, route;


CREATE OR REPLACE TABLE q7_confounding_levels AS
WITH pooled AS (
    -- Levels 1-3: one median per slot over a pool of fares.
    SELECT
        CASE WHEN GROUPING(cabin_class) = 1 THEN 1
             WHEN cabin_class = 'Economy'   THEN 2
             ELSE 3 END                                                  AS level_order,
        CASE WHEN GROUPING(cabin_class) = 1 THEN 'Naive: all fares pooled'
             ELSE 'Within class: ' || cabin_class END                    AS level,
        count(*)          FILTER (WHERE dep_bucket = getvariable('slot_a')) AS n_early,
        median(price_inr) FILTER (WHERE dep_bucket = getvariable('slot_a')) AS median_early,
        count(*)          FILTER (WHERE dep_bucket = getvariable('slot_b')) AS n_night,
        median(price_inr) FILTER (WHERE dep_bucket = getvariable('slot_b')) AS median_night
    FROM fares
    WHERE include_in_analysis
      AND dep_bucket IN (getvariable('slot_a'), getvariable('slot_b'))
    GROUP BY GROUPING SETS ((), (cabin_class))
),

within_cells AS (
    -- Level 4: summarise the per-cell comparisons.
    SELECT
        4                                                    AS level_order,
        'Within route + class'                               AS level,
        sum(n_early)                                         AS n_early,
        NULL::DOUBLE                                         AS median_early,
        sum(n_night)                                         AS n_night,
        NULL::DOUBLE                                         AS median_night,
        median(diff_rupees)                                  AS diff_rupees,
        median(diff_pct)                                     AS diff_pct,
        count(*)                                             AS cells,
        count(*) FILTER (WHERE outcome = 'Early morning dearer')  AS cells_early_dearer,
        count(*) FILTER (WHERE outcome = 'Early morning cheaper') AS cells_early_cheaper,
        count(*) FILTER (WHERE outcome = 'Tie')                   AS cells_tied
    FROM q7_cells
    WHERE is_sufficient
)

SELECT
    level_order,
    level,
    n_early,
    median_early,
    n_night,
    median_night,
    median_early - median_night                                       AS diff_rupees,
    round(100.0 * (median_early - median_night) / median_night, 1)    AS diff_pct,
    NULL::BIGINT AS cells,
    NULL::BIGINT AS cells_early_dearer,
    NULL::BIGINT AS cells_early_cheaper,
    NULL::BIGINT AS cells_tied
FROM pooled
UNION ALL
SELECT
    level_order, level, n_early, median_early, n_night, median_night,
    diff_rupees, round(diff_pct, 1), cells, cells_early_dearer,
    cells_early_cheaper, cells_tied
FROM within_cells
ORDER BY level_order;


CREATE OR REPLACE TABLE q7_class_mix AS
SELECT
    CASE dep_bucket WHEN 'Early_Morning' THEN 'Early morning (04:01-08:00)'
                    ELSE 'Night (20:01-23:59)' END                  AS slot,
    count(*)                                                         AS n,
    count(*) FILTER (WHERE cabin_class = 'Business')                 AS n_business,
    round(100.0 * count(*) FILTER (WHERE cabin_class = 'Business') / count(*), 1)
                                                                     AS business_share_pct,
    round(avg(price_inr))                                            AS mean_fare,
    median(price_inr)                                                AS median_fare
FROM fares
WHERE include_in_analysis
  AND dep_bucket IN (getvariable('slot_a'), getvariable('slot_b'))
GROUP BY dep_bucket
ORDER BY dep_bucket;
