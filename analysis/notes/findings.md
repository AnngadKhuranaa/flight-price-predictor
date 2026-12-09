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

## Q5 Day of week (`sql/34_day_of_week.sql`)

**Method.** The raw files have a travel date, so this analysis runs. But all fares were scraped on one day, so each travel date is also exactly one days-left value. A plain weekday median mixes in the booking curve: Friday's dates include day 1, the dearest day, and Monday's dates start at day 4. Each date's median is therefore divided by its centred 7-day average (one of each weekday), which cancels the booking-curve trend. Only days 4–46 are used, because they have a full window.

- **In economy, Tuesday and Monday are the cheapest days to fly, and Saturday the dearest.** Tuesday is a median 3.7% below that week's average and Monday 3.5% below. Tuesday is the cheapest weekday on 18 of 30 routes and Monday on 11. Saturday is +1.9% and the dearest day on 12 routes. The Monday/Tuesday vs Saturday gap is about 5–6%, roughly ₹300 on a ₹5,500 fare. That is real but small next to booking-window savings of about ₹8,500.
- **The result holds on the flat part of the curve.** Using only days 15–46, where the curve barely moves, gives Monday −2.8%, Tuesday −2.2% and Saturday +1.4%. Only 7 weeks of dates are covered, and Holi (Fri 18 Mar) is one of them.
- **Business fares do not depend on the weekday.** The median is within ±0.1% of the weekly average every day, and no weekday is cheapest on more than 16 of 30 routes. Business fares often stay at exactly the same price across dates.

## Q6 Fair comparisons (`sql/35_fair_comparisons.sql`)

- **Business costs about 9× economy on the same airline and route if you book a month ahead, but only about 4× in the last 3 days.** Air India: 10.0× at 31–49 days, 3.9× at 1–3 days. Vistara: 9.3×, falling to 4.3×. The multiple shrinks because economy fares triple near departure while business barely moves. In rupees the gap stays at about ₹38k–51k. Overall, Air India's premium is 8.6× and Vistara's 9.0×. Holding stops equal (1-stop vs 1-stop) gives 8.8× and 8.9×, so the premium is not a stops-mix effect. Business is at least 2.9× economy in every airline × route × window cell.
- **Per hour in the air, Delhi trunk routes are the best value and Kolkata routes the worst.** On non-stop economy flights, DEL→MAA costs ₹968 per flight hour and CCU→MAA ₹2,261 (2.3×). All 6 best-value routes touch Delhi. 6 of the 10 worst-value routes touch Kolkata, along with BOM↔HYD (₹2,064–2,176/h).
- **Per hour of flight, the "cheapest route" ranking reshuffles, and flight length barely explains it.** MAA→BLR has the lowest fare (#1) but is only #13 per hour. DEL→MAA is #13 by fare but #1 per hour. Across routes, flight hours and fare per hour are barely related (r = −0.14). Competition on the route seems to matter more than distance; this is an association, not a tested cause.

## Q7 Confounding demo (`sql/36_confounding_demo.sql`)

- **Naive: early-morning flights look 7.7% cheaper than night flights.** Pooled over all fares, the medians are ₹7,212 vs ₹7,813, a ₹601 gap.
- **Fair: early morning is not cheaper; it is slightly dearer.** Within economy it is 4.6% dearer (₹5,777 vs ₹5,525), and within business 0.8% dearer (₹53,645 vs ₹53,209). Within route and class, early morning is dearer in 33 of 60 cells, cheaper in 14 and tied in 13 (median gap +0.2%).
- **Why it flips: class mix.** 36.4% of night fares are business against 30.1% of early-morning fares, and a business fare is about 10× an economy fare. The pool with more business tickets gets a higher overall median whatever the departure time. Pooled means flip the same way (₹20,370 vs ₹23,062). This pair was chosen after screening all airline, stops and departure-slot pairs. Airline and stops comparisons kept their direction; this was the clearest reversal.

## Q8 Regression: what drives fares (`src/model.py`, `sql/37_model_frame.sql`, `notebooks/03_model.ipynb`)

**Method.** OLS of ln(price) on days-left bucket, airline, route, departure slot and stops, fitted separately for economy (206,670 fares) and business (93,487). A pooled model adds a class term to measure the class gap. Effects are 100·(e^b − 1)% against the most common level (31–49 days, Vistara, DEL-BOM, Morning, 1 stop), and the ₹ figures are taken at each class's median fare (₹5,772 economy, ₹53,164 business). The 95% CIs are clustered by flight and by travel date. Plain HC3 errors are 6–8× narrower and would overstate precision, because the same flight repeats on up to 49 dates. Weekday has its own model with a smooth days-left curve (see the notebook for why). The days-left buckets were revised once after the residual check: day 15 is half-way down the two-week fare cliff, so the boundary moved from 14/15 to 15/16.

- **The booking window is the biggest economy driver, even with everything else held equal.** Against booking 31–49 days ahead, the last 3 days add +176% (CI +160 to +193%, about ₹10,100), and 8–15 days still adds +99%. From 16 days out the premium drops to +13%, and at 22–30 days it is +7%. Business moves far less: +20% in the last 3 days and under +2% from 8 days out. About 10 points of the economy +176% is a weekend effect, because days 1–3 are Fri–Sun; with weekday held constant it is +165%.
- **Airline and stops come next; some of the raw gaps were mix.** In economy, AirAsia is −47% against Vistara (about −₹2,740) and IndiGo −29%. Non-stop is −35% against 1 stop in economy and −49% in business (about −₹25,900). Holding the other factors equal shrinks the raw gaps. Vistara's typical 2.4× premium over AirAsia (Q2) becomes 1.9×, and 1-stop's +72% over non-stop (Q4) becomes +54%. Business class costs +659% over economy (about 7.6×, CI 6.9–8.3×) on the same route, airline, slot, stops and booking window.
- **Departure time and weekday are small next to these.** Departure-time effects are within ±7%. Only economy evening and night (−6% and −7% against morning) are clearly different from zero. In business, no slot is. Weekday (economy): Monday and Tuesday are cheapest, and Friday–Sunday are +6–8%. Q5's detrended index agrees on the pattern (Friday–Sunday +4–6%), and the estimates move under 2 points across spline settings. Business weekday effects are all within 2%.
- **Fit.** R² is 0.68 for economy and 0.63 for business, and the same on a held-out 20%, so there is no overfitting. The median prediction error is 18% in economy and 10% in business. Residuals are heavy-tailed (kurtosis 4.5) and wider in the last 3 days. Route effects in economy range from −18% (MAA→HYD) to +26% (CCU→BLR) against DEL-BOM, and Kolkata routes are the dearest (consistent with Q6).

**What this can and cannot claim.** It can claim associations with the listed factors held equal, their relative sizes, and uncertainty that allows for repeated flights and shared travel dates. It cannot claim causation: days left are different travel dates seen on one scrape day, not one ticket tracked over time, and demand, seats left and holidays are not observed. Factors outside the model (fare class, baggage, refundability) are not held equal. The numbers are 2022 EaseMyTrip fares: Go First has stopped flying and Vistara has merged into Air India, so airline effects are historical. The ₹ figures only translate the % effects at the 2022 median fare. With a typical error of 18%, the model is not a fare quote.

## JSON export for the app (`sql/40_exports.sql`, `src/export_json.py`)

- **Every route has an answer card in both classes, but business confidence is mostly not "high".** All 60 route × class pairs have 30+ fares in both the best window and the last 3 days. All 30 economy cards are high confidence: the middle half of best-window fares and of last-minute fares never overlap. In business, 10 are high, 17 medium (the ranges overlap) and 3 low. On BOM→CCU, CCU→BOM and MAA→DEL the last 3 days were 6–7% (about ₹3,300–3,600) cheaper than the "best" window, so the app is told booking early did not save money there.
- **Thin cells are marked, not dropped: 126 of 4,137 exported cells are under 30 fares.** On the booking curve, 52 of 2,940 route-days are thin: 38 of them are day 1, and 24 have no fares at all. Late-night departures are thin on 45 of 60 route × class pairs, and business 2+ stops on 23 of 30. One airline cell is thin (SpiceJet HYD→MAA, 15 fares). Each one keeps its count, but its fare and rank are null, so the app can only show "not enough data".
- **The home page headlines match the route pages because they come from the same export tables.** Economy: the best window saves a typical 64% (about ₹8,600), starting a median 22 days out. The steepest weekly rise falls between about 17 and 10 days out on 21 of 30 routes (+115%). Non-stop is cheaper than 1 stop on 28 of 30 routes. Morning (08:01–12:00) is never the cheapest slot (+25% vs the cheapest). Business: the typical saving is 10%, smaller than economy's on all 30 routes.
