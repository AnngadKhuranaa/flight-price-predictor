# Reconciliation: our pipeline (from raw) vs Kaggle's cleaned CSV

**Result: an exact match.** We parse the raw `economy.csv` and `business.csv` ourselves (`sql/10_staging.sql`). Every one of Kaggle's 300,153 cleaned rows pairs with exactly one of our rows. On every pair, airline, departure bucket, arrival bucket and stops agree. The 108 raw rows Kaggle does not have all have a known reason. Price summaries by class are identical.

Built by `sql/21_reconcile.sql` (tables `recon_*`) and enforced by `tests/test_reconciliation.py`.

## How rows were paired

Kaggle's file has no id pointing back to the raw lines. So rows are paired with a **multiset join** on class, flight code, source, destination, days_left, price and duration in minutes. Rows with an identical key are paired in file order through an occurrence number.

Days_left, price and duration are part of the key. A complete match therefore also proves that our parsing of those three fields gives Kaggle's values on every row.

The pairing is also consistent with file order. Walking our rows in raw order (economy, then business), the paired Kaggle row ids only ever increase (0 inversions across 300,153 pairs). In other words, Kaggle's file is the raw files stacked in order, minus 108 rows.

## Row counts

| | Economy | Business | Total |
|---|---:|---:|---:|
| Raw rows (ours, `fares`) | 206,774 | 93,487 | 300,261 |
| Kaggle clean rows | 206,666 | 93,487 | 300,153 |
| Paired | 206,666 | 93,487 | 300,153 |
| Kaggle rows with no partner | 0 | 0 | 0 |
| Raw rows with no Kaggle partner | 108 | 0 | 108 |
| Rows we analyse (`include_in_analysis`) | 206,670 | 93,487 | 300,157 |

### Why 108 raw rows are not in Kaggle's file

| Reason | Rows | What we do |
|---|---:|---|
| Star Air (61) and TruJet (41): regional airlines on 2–4 routes, under 0.1% of economy fares | 102 | Keep in the table, flag `is_small_airline`, exclude from analysis |
| Exact duplicates: rows E-000564 and E-006182 repeat E-000517 and E-006081 (both Air India, Delhi→Mumbai) | 2 | Keep the first copy, flag the repeat `is_duplicate`, exclude it |
| Malformed duration: written `1.03h m` instead of `27h 25m` (4 Go First rows) | 4 | **Recover and keep** (see below) |

This resolves the 6 "unexplained" Air India and Go First rows from `data_profile.md`. They are 2 duplicates and 4 malformed durations.

### The 4 malformed durations

The 4 malformed values look like `D.HHh m`, which reads as days.hours with the minutes missing. The clock times prove it. For example, `E-111316` departs 05:45 and arrives 09:30 with `1.03h m`, which is 1 day + 3h 45m. In all 4 rows the hours in the raw text match the departure-to-arrival clock gap. That lets us recover the exact minutes (1,505 to 1,665 min, about 25–28 h), and the rows are marked `duration_parse = 'recovered_from_clock'`. Kaggle dropped these rows. We keep them, which is why we analyse 4 more economy rows than Kaggle.

## Field agreement on the 300,153 paired rows

| Field | Agree |
|---|---:|
| Airline (Kaggle `Air_India`/`GO_FIRST`/`Indigo` vs ours `Air India`/`Go First`/`IndiGo`) | 100% |
| Departure time-of-day bucket | 100% |
| Arrival time-of-day bucket | 100% |
| Stops (zero / one / two_or_more vs 0 / 1 / 2) | 100% |

**Time-of-day cut points.** The data does not define Kaggle's buckets. We recovered them by lining up raw clock times against Kaggle's labels. Each bucket ends on the hour, and the end is inclusive:

| Bucket | Clock times |
|---|---|
| Late_Night | 00:00–04:00 |
| Early_Morning | 04:01–08:00 |
| Morning | 08:01–12:00 |
| Afternoon | 12:01–16:00 |
| Evening | 16:01–20:00 |
| Night | 20:01–23:59 |

For example, 08:00 is Early_Morning and 08:05 is Morning. No raw departure or arrival falls exactly on 00:00, so placing midnight in Late_Night is our own choice.

**days_left.** We compute it as `travel_date − 2022-02-10`. The raw files have no scrape date. This date is inferred from the one-to-one mapping between the 49 travel dates and days_left 1–49. Every paired row agrees with Kaggle's days_left, which confirms the inference. One consequence: each days_left value is exactly one travel date and one weekday.

## Price summary by class (₹)

| Dataset | Class | Rows | Min | P25 | Median | P75 | Max | Mean |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Kaggle clean | Economy | 206,666 | 1,105 | 4,173 | 5,772 | 7,746 | 42,349 | 6,572.3 |
| Ours, all raw rows | Economy | 206,774 | 1,105 | 4,173 | 5,772 | 7,746 | 42,349 | 6,571.2 |
| Ours, analysed | Economy | 206,670 | 1,105 | 4,173 | 5,772 | 7,746 | 42,349 | 6,572.3 |
| Kaggle clean | Business | 93,487 | 12,000 | 45,185 | 53,164 | 60,396 | 123,071 | 52,540.1 |
| Ours, all raw rows | Business | 93,487 | 12,000 | 45,185 | 53,164 | 60,396 | 123,071 | 52,540.1 |
| Ours, analysed | Business | 93,487 | 12,000 | 45,185 | 53,164 | 60,396 | 123,071 | 52,540.1 |

The analysed set has the same quartiles as Kaggle's and the same mean to the rupee. The only gap is in the "all raw rows" economy mean (₹1.1 lower), which comes from the small airlines and duplicates.

## Quality flags in `fares` (see `sql/20_clean.sql`)

| Flag | Rows | In analysis? |
|---|---:|---|
| `is_duplicate` | 2 | No |
| `is_impossible_duration` | 0 | No |
| `is_small_airline` | 102 | No |
| `is_price_outlier` (IQR by route + class) | 22,988 | **Yes** |

**Impossible durations: none.** We checked four rules: unparseable duration; departure + duration not landing on the arrival clock time; a non-stop over 5 h; and a connection faster than the route's fastest non-stop. No row breaks any of them. Every parsed duration matches the clock times to the minute. Non-stops run 50–215 min. Long itineraries (27,675 analysed rows over 24 h, maximum 49 h 50 m) are consistent with their clock times, so they are real tickets, not errors.

**Why price outliers stay in the analysis.** The IQR fences pool every booking window on a route. The last-minute price rise therefore gets flagged as "outlier" itself: 54.9% of economy fares booked 1–3 days out are flagged high, compared with 1.2% of fares booked 15+ days out. Deleting them would delete the main effect this project measures. They are real prices a traveller could pay, and medians barely move because of them. The flag remains available for any analysis that wants a sensitivity check.

## Differences from Kaggle, summarised

1. We keep 4 rows Kaggle dropped (malformed durations, recovered exactly).
2. We use brand spellings: Air India, Go First, IndiGo (Kaggle: Air_India, GO_FIRST, Indigo).
3. We keep the travel date (and weekday). Kaggle replaced it with days_left.
4. We flag rather than delete: duplicates, small airlines and outliers are all still in `fares`.
