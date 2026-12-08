# Data profile (raw files, nothing transformed)

Profiled with DuckDB, reading every column as text first so nothing is silently coerced. Files are in `analysis/data/raw/archive-2/` (note the extra `archive-2/` folder from the Kaggle unzip; the load step must point there, or the files should be moved up one level).

| File | Rows | Columns | Size |
|---|---|---|---|
| Clean_Dataset.csv | 300,153 | 12 | 24.7 MB |
| economy.csv | 206,774 | 11 | 21.1 MB |
| business.csv | 93,487 | 11 | 9.9 MB |

`economy.csv` + `business.csv` = 300,261 rows, 108 more than `Clean_Dataset.csv`. Why: see Reconciliation below.

## 1. Clean_Dataset.csv

Columns and inferred types: `(unnamed index)` BIGINT, `airline` text, `flight` text (e.g. `SG-8709`), `source_city` text, `departure_time` text bucket, `stops` text, `arrival_time` text bucket, `destination_city` text, `class` text, `duration` DOUBLE (hours), `days_left` BIGINT, `price` BIGINT (₹).

- **Nulls: none in any column.** No fully duplicated rows (300,153 distinct of 300,153). No source = destination rows.
- First column has an empty header (a pandas index leftover, 0 to 300,152). It carries no information.
- No date column. `days_left` ranges 1–49 (49 distinct).
- `price`: ₹1,105 to ₹123,071. Median ₹7,425 overall; Economy median ₹5,772 (₹1,105 to ₹42,349), Business median ₹53,164 (₹12,000 to ₹123,071).
- `duration`: 0.83 to 49.83 hours, median 11.25.

Categorical values (row counts):

| Column | Values |
|---|---|
| airline | Vistara 127,859; Air_India 80,892; Indigo 43,120; GO_FIRST 23,173; AirAsia 16,098; SpiceJet 9,011 |
| source_city | Delhi 61,343; Mumbai 60,896; Bangalore 52,061; Kolkata 46,347; Hyderabad 40,806; Chennai 38,700 |
| destination_city | Mumbai 59,097; Delhi 57,360; Bangalore 51,068; Kolkata 49,534; Hyderabad 42,726; Chennai 40,368 |
| departure_time | Morning 71,146; Early_Morning 66,790; Evening 65,102; Night 48,015; Afternoon 47,794; **Late_Night 1,306** |
| arrival_time | Night 91,538; Evening 78,323; Morning 62,735; Afternoon 38,139; Early_Morning 15,417; Late_Night 14,001 |
| stops | one 250,863; zero 36,004; two_or_more 13,286 |
| class | Economy 206,666; Business 93,487 |

Airline x class: Business exists only for Vistara (60,589) and Air_India (32,898). Economy has all six airlines.

Sample rows:

```
99937   Vistara   UK-810  Bangalore Early_Morning one  Afternoon   Mumbai Economy  7.00 34  6568
5748    Vistara   UK-933  Delhi     Afternoon     zero Evening     Mumbai Economy  2.17 30  2700
707     Air_India AI-537  Delhi     Evening       one  Morning     Mumbai Economy 15.83  5 12990
294817  Air_India AI-440  Chennai   Early_Morning one  Late_Night  Bangalore Business 18.00 28 60260
```

## 2. economy.csv and business.csv (raw)

Same 11 columns in both: `date, airline, ch_code, num_code, dep_time, from, time_taken, stop, arr_time, to, price`. Both have a UTF-8 BOM on the header, so the first column name is read as `﻿date` unless the file is opened with `utf-8-sig`. `from` and `to` are SQL reserved words and need quoting.

**Nulls: none** in any column in either file (checked for NULL and blank strings).

All values arrive as text and need parsing:

| Column | Raw format | Notes |
|---|---|---|
| date | `11-02-2022` (DD-MM-YYYY) | 49 distinct dates, 11 Feb to 31 Mar 2022, in both files. This is the travel date (see "Date and days_left"). |
| price | `"5,953"` | Comma thousands separator, quoted. All parse to integers after removing the comma. Economy ₹1,105 to ₹42,349 (median ₹5,772). Business ₹12,000 to ₹123,071 (median ₹53,164). |
| dep_time, arr_time | `18:55` | Clean `HH:MM` everywhere. No arrival day offset ("+1 day") is recorded, so overnight arrival has to be inferred. |
| time_taken | `02h 10m` | Always `HHh MMm`, except 45 economy rows written `7h 20m` (hour not zero padded) and 4 Go First economy rows written `1.03h m` (days.hours; see reconciliation.md). Parse to minutes; do not sort as text. |
| stop | see below | Dirty. |
| num_code | `8709` | Text of an integer. `ch_code` + `num_code` makes the flight code in the clean file (`SG-8709`). |

`stop` is the messiest column: 37 distinct strings in economy, 25 in business. After trimming whitespace there are only three real values, plus a route note.

| Meaning | Economy rows | Business rows |
|---|---|---|
| `non-stop ` (trailing space) | 27,942 | 8,102 |
| `1-stop` followed by a newline, about 12 tabs and a second line that is blank or `Via <place>` | 166,627 (162,114 blank + 4,513 with a `Via` note) | 84,302 (81,489 blank + 2,813 with a `Via` note) |
| `2+-stop` | 12,205 | 1,083 |

The via note mixes airport codes and city names for the same place (`Via PAT` and `Via Patna`; `Via BBI` and `Via Bhubaneswar`; `Via IXU`, `Via IDR`, ...), so any use of the layover city needs a mapping. The layover is not needed for the planned analysis; the stop count is.

Categorical values (row counts):

| Column | economy.csv | business.csv |
|---|---|---|
| airline | Vistara 67,270; Air India 47,996; Indigo 43,120; GO FIRST 23,177; AirAsia 16,098; SpiceJet 9,011; **StarAir 61; Trujet 41** | Vistara 60,589; Air India 32,898 |
| ch_code | UK, AI, 6E, G8, I5, SG, S5, 2T (maps 1:1 to airline) | UK, AI |
| from / to | the same six cities; 30 directed routes, 3,962 to 10,144 rows per route | the same six cities |

Naming differs from the clean file: raw `Air India` / `GO FIRST` vs clean `Air_India` / `GO_FIRST`. Cities are spelled the same.

Sample rows (economy):

```
31-03-2022 Air India AI 673  07:55 Mumbai  09h 10m 1-stop (Via PAT)  17:05 Chennai  "5,507"
13-03-2022 GO FIRST  G8 7556 15:30 Hyderabad 05h 40m 1-stop          21:10 Mumbai   "4,165"
```

Sample rows (business):

```
07-03-2022 Air India AI 435 05:55 Delhi   03h 50m 1-stop 09:45 Mumbai    "29,776"
18-03-2022 Vistara   UK 927 09:30 Delhi   13h 20m 1-stop 22:50 Bangalore "49,177"
```

## 3. Reconciliation: raw vs clean

- Business: 93,487 raw rows = 93,487 clean rows. Min, max and median price match. Airline split matches.
- Economy: 206,774 raw vs 206,666 clean, a gap of 108. Explained: StarAir (61) + Trujet (41) = 102 airlines that Kaggle's cleaned file dropped, plus 2 Air India rows (47,996 vs 47,994) and 4 GO FIRST rows (23,177 vs 23,173). The Air India and GO FIRST gaps (6 rows) are now explained: the 2 exact duplicates (Air India) and 4 rows with a malformed duration (Go First). See `reconciliation.md`.
- Clean has no date; it has `days_left` instead. Raw has the date but no `days_left`.

## 4. Obvious problems and things to decide later

1. **Date and days_left are one-to-one.** Raw has 49 distinct dates (11 Feb to 31 Mar 2022); clean has `days_left` 1 to 49. This implies a single scrape on about 10 Feb 2022 and `days_left` = travel date minus scrape date. (Not verified yet: raw has no `days_left` to check against. To be confirmed when the files are joined.) Consequences:
   - Each `days_left` value is exactly one travel date, so the booking curve is a cross-section of different travel dates, not one flight tracked over time. The curve therefore mixes "days left" with "which date".
   - Day of week and days_left are tangled: each `days_left` is one weekday. Day-of-week effects can only be separated from booking-window effects by comparing the same weekday across weeks.
   - This must be stated as a limitation in the app and report.
2. **Same flight code, different itineraries.** Flight number is not a unique key. In economy, 41,172 groups share (date, flight, departure time, route) but have different durations (41,160 of them) and, in 20,496 of them, different prices. These are the same flight number sold with different connections. Do not treat flight code as a flight identifier or count unique flights from it.
3. **Exact duplicates in raw economy: 2 rows** (206,774 total, 206,772 distinct). Business has none. Candidate to drop with a log entry.
4. **Late_Night departures: only 1,306 rows** in clean (0.4%). Most route x class x airline cells for this bucket will fall under the 30-row minimum from SPEC 7.
5. **Thin airlines in raw economy.** StarAir (61 rows) and Trujet (41 rows) are not in the clean file and are too small for any airline comparison. They should be excluded from airline analysis, with the exclusion logged.
6. **Business class is only Vistara and Air India.** Airline comparisons in business are a two-airline comparison. Cross-class airline conclusions are not possible for the other four.
7. **Very long durations.** Clean max duration 49.83 h; raw business max 47h 45m; 47 economy and 3 business rows have 40+ hours. These are multi-connection itineraries on a domestic network and are legitimate but extreme; they distort fare per hour. Flag, do not delete.
8. **Price extremes.** Economy: 501 rows under ₹1,500 and 80 rows above ₹30,000. Plausible but to be flagged with the IQR rule by route + class (SPEC 7), not deleted.
9. **Stop values need normalising** (whitespace, tabs, newlines, mixed `Via` notes) and mapped to zero / one / two_or_more to match the clean file.
10. **Arrival day not recorded.** Raw has arrival clock time only, so any "arrives next day" logic must come from duration, not from `arr_time`.
11. **Prices are text with commas** and header has a BOM; both need handling in the loader.
12. **Unnamed index column** in Clean_Dataset.csv; ignore it.
13. **Time-of-day buckets in clean** (`Early_Morning`, `Morning`, ...) are not defined in the data. Raw has exact times, so buckets can be rebuilt from `dep_time` with documented cut points, which also lets us check how Kaggle drew them.
14. **Directed routes: 30 in both files**, as the spec says. No same-city rows.
15. **Scope of time:** one scrape, early 2022, one booking site. Go First and Vistara statuses have changed since (see SPEC limitations).
