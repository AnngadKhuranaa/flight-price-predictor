# Findings

Plain-English findings with numbers, added after each analysis step.

## Data pipeline and reconciliation (`sql/00`–`21`)

- **Our pipeline from the raw files reproduces Kaggle's cleaned dataset exactly.** All 300,153 Kaggle rows pair with one of our rows. On every pair, airline, departure and arrival time-of-day and stops agree. The 108 extra raw rows are 102 fares from two tiny regional airlines (Star Air, TruJet), 2 exact duplicates and 4 rows with a garbled duration.
- **No fare had an impossible duration.** We checked the 300,261 raw fares against their departure and arrival clock times, and every one agrees to the minute. Non-stops take 50–215 minutes. 27,675 fares we analyse are itineraries over 24 hours (up to 49 h 50 m). They are real tickets but distort "fare per hour", so later analyses will need to handle them.
- **A standard outlier rule would have deleted the main finding.** Flagging prices with the IQR rule within route and class marks 55% of economy fares booked 1–3 days ahead as outliers, against 1% of fares booked 15+ days ahead. The last-minute price rise is the signal, not noise, so outliers are flagged and kept.
