# Findings

Plain-English findings with numbers, added after each analysis step.

## Data pipeline and reconciliation (`sql/00`–`21`)

- **Our pipeline from the raw files reproduces Kaggle's cleaned dataset exactly.** All 300,153 Kaggle rows pair with one of our rows. On every pair, airline, departure and arrival time-of-day and stops agree. The 108 extra raw rows are 102 fares from two tiny regional airlines (Star Air, TruJet), 2 exact duplicates and 4 rows with a garbled duration.
- **No fare had an impossible duration.** We checked the 300,261 raw fares against their departure and arrival clock times, and every one agrees to the minute. Non-stops take 50–215 minutes. 27,675 fares we analyse are itineraries over 24 hours (up to 49 h 50 m). They are real tickets but distort "fare per hour", so later analyses will need to handle them.
- **A standard outlier rule would have deleted the main finding.** Flagging prices with the IQR rule within route and class marks 55% of economy fares booked 1–3 days ahead as outliers, against 1% of fares booked 15+ days ahead. The last-minute price rise is the signal, not noise, so outliers are flagged and kept.

## Q1 Booking curve (`sql/30_booking_curve.sql`)

All on 300,157 analysable fares, compared within route and class.

**Best-window rule.** First, average the daily medians over a centred 7-day window. Each days-left value is a single travel date and so a single weekday, and a 7-day window holds each weekday once, which cancels weekend spikes. The best window is then the unbroken run of days (from day 4 on) whose smoothed fare stays within 10% of the cheapest point, taken around that cheapest point. At 5% the windows shrink to a median start of day 38, because the economy plateau still moves 5–8% from week to week. At 10% the median start is day 22, and at 15% it is day 19.5 (`q1_window_sensitivity.csv`).

- **Economy: book about 3 weeks ahead and you avoid paying roughly 3× the fare.** On all 30 economy routes, the best window saves 52–76% against booking in the last 3 days. The median saving is 64%, about ₹8,575 a ticket. The window starts at a median of 22 days out (18–45). The middle 50% of best-window fares and of last-minute fares never overlap on any route. Example, Delhi→Mumbai: ₹4,161 if booked 24–49 days ahead, against ₹12,912 in the last 3 days.
- **The sharpest rise comes about two weeks before departure.** On 21 of 30 economy routes, the steepest week-on-week rise lands between 16–18 and 9–11 days out. The median fare roughly doubles in that week (median +115%, about ₹5,700). Each week is compared with the same weekday a week earlier, so the weekday effect is kept out.
- **Business-class timing matters much less.** The median saving is 10% (about ₹5,600). The window starts within 9 days of departure on 26 of 30 routes, and on 17 of them any day from day 4 on is near the floor. On 3 routes (BOM→CCU, CCU→BOM, MAA→DEL), the last 3 days were actually 6–7% cheaper than the "best" window. The middle-50% ranges are clearly apart on only 10 of 30 business routes.

## Q2 Airline by route (`sql/31_airline_by_route.sql`)

- **AirAsia is the cheapest economy airline on 27 of 30 routes.** Go First is cheapest on the other 2 (HYD↔MAA) and IndiGo on 1. Vistara's median economy fare is typically 2.4× AirAsia's on the same route, and Air India's 2.4×. The typical gap between the cheapest and dearest airline on a route is ₹3,733 (2.5×).
- **The cheapest airline changes when you book late.** Booked 15–30 days out, AirAsia is cheapest on all 30 economy routes. In the last 3 days it is cheapest on only 3, and IndiGo on 14. The overall cheapest airline stays cheapest in every booking window on just 2 of 30 economy routes. That is why the "Usually cheapest" tag needs a win in at least half the windows, as well as being cheapest overall.
- **In business, Air India is usually cheaper than Vistara.** Air India is cheaper on 24 of 30 routes and tied on 4. When Vistara costs more, the gap is very often exactly ₹12,320, which looks like a fixed fare-class step. The ranking holds in every booking window on 27 of 30 business routes.

## Q3 Departure time (`sql/32_departure_time.sql`)

- **Morning departures (08:00–12:00) are the dearest economy slot and are never the cheapest.** Morning is not the cheapest slot on any of the 30 routes. Its median fare is a median 25% above the cheapest slot on the same route, and early morning (04:00–08:00) is 20% above.
- **Evening and late night are the cheap slots in economy.** Evening (16:00–20:00) is cheapest on 10 of 30 routes, at a median 7% above the best slot. Late night (00:00–04:00) is cheapest on 10 of the 14 routes where it has 30+ fares, but it has few flights.
- **In business, afternoon and night are cheapest** (+1–2% above the best slot, each cheapest on 13 of 30 routes). Morning is still the dearest at +16%. Late-night business departures are too few to rank (1 route).

## Q4 Stops (`sql/33_stops.sql`)

- **A connection does not save money: non-stop is cheaper.** On 28 of 30 economy routes, non-stop is cheaper than 1 stop, and the median 1-stop fare is 72% higher. In business, non-stop is cheaper on all 25 routes with enough non-stop fares (1 stop +139%).
- **This is not just airline mix.** Within the same airline and route, non-stop is cheaper in 113 of 132 economy comparisons and in 43 of 43 business ones. The exception is AirAsia, whose non-stop is cheaper in only 7 of 18 routes; its connections are priced about the same as its non-stops.
- **Per hour, connections look cheap only because they are slow.** The median economy fare per hour of travel is ₹1,564 for non-stop and ₹517 for 1 stop, about 3× less. But a 1-stop trip takes a median 11.3 hours against 2.2, about 5× longer.
