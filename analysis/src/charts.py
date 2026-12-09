"""Finding-titled charts for analysis questions 1-7.

Every chart reads the q*_ tables built by sql/30-36, states its finding in the
title (numbers computed from the data, never typed in), labels axes with units
and carries a source note. PNGs are written to analysis/charts/.

Colours: series blue / orange pass the dataviz palette validator (lightness,
chroma, colour-blind separation). Orange is low-contrast on white, so it is
always paired with a legend or direct label.
"""

from __future__ import annotations

import textwrap
from pathlib import Path

import duckdb
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.ticker import FuncFormatter, MaxNLocator  # noqa: E402

CHART_DIR = Path(__file__).resolve().parents[1] / "charts"

BLUE = "#1b64be"        # series 1
ORANGE = "#f47230"      # series 2
GREY = "#9aa0a6"        # context / "other"
BAND = "#cce3fd"        # light step of the blue ramp (IQR band)
WINDOW = "#e8f0e9"      # very light green wash for the best window
TEXT = "#202124"
TEXT_2 = "#5F6368"
GRID = "#e8eaed"

SOURCE = (
    "Source: EaseMyTrip one-way fares (Kaggle, Bathwal), travel dates 11 Feb–31 Mar 2022, "
    "scraped 10 Feb 2022. Medians within route and class; cells under 30 fares excluded."
)

plt.rcParams.update(
    {
        "font.family": "DejaVu Sans",  # ships with matplotlib and has the ₹ glyph
        "font.size": 10,
        "axes.edgecolor": GRID,
        "axes.labelcolor": TEXT_2,
        "axes.titlesize": 13,
        "axes.titleweight": "bold",
        "axes.titlecolor": TEXT,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.grid": True,
        "axes.axisbelow": True,
        "grid.color": GRID,
        "grid.linewidth": 0.8,
        "xtick.color": TEXT_2,
        "ytick.color": TEXT_2,
        "legend.frameon": False,
        "figure.dpi": 150,
    }
)

rupees = FuncFormatter(lambda v, _: f"₹{v:,.0f}")
percent = FuncFormatter(lambda v, _: f"{v:+.0f}%" if v else "0%")


def inr(value: float) -> str:
    return f"₹{value:,.0f}"


def arrow(route: str) -> str:
    return route.replace("-", "→")


def finish(fig: plt.Figure, title: str, subtitle: str, name: str) -> Path:
    """Finding title + subtitle at the top, source note at the bottom, save.

    Title, subtitle and source are placed in fixed inch offsets so they never
    collide with the plot, whatever the figure height.
    """
    width_in, height_in = fig.get_size_inches()
    chars = int(width_in * 8.6)  # ~characters per line at 13pt bold (digits/₹ run wide)
    title = textwrap.fill(title, chars)
    subtitle = textwrap.fill(subtitle, int(chars * 1.25))
    title_lines, sub_lines = title.count("\n") + 1, subtitle.count("\n") + 1

    def y_from_top(inches: float) -> float:
        return 1 - inches / height_in

    fig.text(0.02, y_from_top(0.15), title, ha="left", va="top",
             fontsize=13, fontweight="bold", color=TEXT, linespacing=1.3)
    sub_top = 0.15 + 0.26 * title_lines + 0.08
    fig.text(0.02, y_from_top(sub_top), subtitle, ha="left", va="top",
             fontsize=10, color=TEXT_2, linespacing=1.3)
    header = sub_top + 0.2 * sub_lines + 0.2
    fig.text(0.02, 0.1 / height_in, SOURCE, ha="left", va="bottom", fontsize=7.5, color=TEXT_2)
    fig.tight_layout(rect=(0, 0.35 / height_in, 1, y_from_top(header)))
    path = CHART_DIR / f"{name}.png"
    fig.savefig(path, facecolor="white")
    plt.close(fig)
    return path


# --- Q1 ------------------------------------------------------------------------


def booking_curve_example(con: duckdb.DuckDBPyConnection, route: str = "DEL-BOM") -> Path:
    curve = con.execute(
        "SELECT days_left, median_fare, p25, p75, smoothed_7d, is_sufficient "
        "FROM q1_booking_curve WHERE cabin_class = 'Economy' AND route = ? ORDER BY days_left",
        [route],
    ).df()
    best = con.execute(
        "SELECT from_day, to_day, median_best, median_last_minute, savings_rupees, savings_pct "
        "FROM q1_best_window WHERE cabin_class = 'Economy' AND route = ?",
        [route],
    ).df().iloc[0]
    jump = con.execute(
        "SELECT from_day, to_day, fare_from, fare_to, jump_pct "
        "FROM q1_steepest_jump WHERE cabin_class = 'Economy' AND route = ?",
        [route],
    ).df().iloc[0]
    ok = curve[curve.is_sufficient]

    fig, ax = plt.subplots(figsize=(10, 5.6))
    ax.axvspan(best.from_day - 0.5, best.to_day + 0.5, color=WINDOW, zorder=0)
    ax.axvspan(0.5, 3.5, color="#fce8e6", zorder=0)
    ax.fill_between(ok.days_left, ok.p25, ok.p75, color=BAND, linewidth=0, label="Middle 50% of fares")
    ax.scatter(ok.days_left, ok.median_fare, s=14, color=GREY, zorder=3, label="Median fare (each travel date)")
    ax.plot(ok.days_left, ok.smoothed_7d, color=BLUE, linewidth=2, zorder=4, label="7-day average of medians")

    ymax = ok.p75.max()
    ax.text((best.from_day + best.to_day) / 2, ymax * 0.97,
            f"Best window\n{best.from_day:.0f}–{best.to_day:.0f} days\nmedian {inr(best.median_best)}",
            ha="center", va="top", fontsize=9, color="#1E8E3E", fontweight="bold")
    ax.text(2, ymax * 0.97, f"Last 3 days\nmedian\n{inr(best.median_last_minute)}",
            ha="center", va="top", fontsize=9, color="#D93025", fontweight="bold")
    ax.annotate(
        f"Steepest jump: {jump.from_day:.0f}→{jump.to_day:.0f} days\n{inr(jump.fare_from)} → {inr(jump.fare_to)} (+{jump.jump_pct:.0f}%)",
        xy=(jump.to_day, jump.fare_to), xytext=(jump.to_day + 9, ymax * 0.72),
        fontsize=9, color=TEXT, arrowprops={"arrowstyle": "-", "color": TEXT_2, "linewidth": 0.8},
    )

    ax.set_xlim(49.5, 0.5)  # time runs left to right, towards departure
    ax.set_ylim(0, ymax * 1.02)
    ax.yaxis.set_major_formatter(rupees)
    ax.set_xlabel("Days before departure (days)")
    ax.set_ylabel("Economy fare (₹)")
    ax.legend(loc="upper left", bbox_to_anchor=(0.0, 0.78), fontsize=8.5)

    title = (
        f"{arrow(route)} economy: booking {best.from_day:.0f}–{best.to_day:.0f} days ahead costs "
        f"{inr(best.median_best)}, vs {inr(best.median_last_minute)} in the last 3 days"
    )
    subtitle = (
        f"Save {inr(best.savings_rupees)} ({best.savings_pct:.0f}%). Best window = days whose 7-day average "
        "stays within 10% of the cheapest point."
    )
    return finish(fig, title, subtitle, f"q1_booking_curve_{route.lower()}_economy")


def savings_by_route(con: duckdb.DuckDBPyConnection) -> Path:
    df = con.execute(
        "SELECT cabin_class, route, savings_pct, savings_rupees FROM q1_best_window WHERE is_sufficient"
    ).df()
    eco = df[df.cabin_class == "Economy"].sort_values("savings_pct")
    bus = df[df.cabin_class == "Business"].sort_values("savings_pct")

    fig, axes = plt.subplots(1, 2, figsize=(11, 8), sharex=True)
    for ax, part, label in [(axes[0], eco, "Economy"), (axes[1], bus, "Business")]:
        colours = [BLUE if v > 0 else GREY for v in part.savings_pct]
        ax.barh([arrow(r) for r in part.route], part.savings_pct, color=colours, height=0.7)
        ax.axvline(0, color=TEXT_2, linewidth=0.8)
        ax.set_title(f"{label}: median saving {part.savings_pct.median():.0f}%", loc="left", fontsize=11)
        ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:.0f}%"))
        ax.set_xlabel("Saving vs booking in the last 3 days (% of last-minute median fare)")
        ax.grid(axis="y", visible=False)
        ax.tick_params(axis="y", labelsize=8)

    neg = (bus.savings_pct <= 0).sum()
    title = (
        f"Booking in the best window saves {eco.savings_pct.min():.0f}–{eco.savings_pct.max():.0f}% "
        f"on every economy route; business saves less (median {bus.savings_pct.median():.0f}%)"
    )
    subtitle = (
        f"Typical economy saving {inr(eco.savings_rupees.median())} per ticket. "
        f"On {neg} business route{'s' if neg != 1 else ''} (grey) the last 3 days were not dearer."
    )
    return finish(fig, title, subtitle, "q1_savings_by_route")


# --- Q2 ------------------------------------------------------------------------


def airline_premium(con: duckdb.DuckDBPyConnection) -> Path:
    df = con.execute(
        """
        SELECT
            airline,
            count(*) FILTER (WHERE rank = 1)                 AS routes_cheapest,
            count(*)                                         AS routes_ranked,
            median(pct_above_cheapest)                       AS median_pct_above
        FROM q2_airline_by_route
        WHERE cabin_class = 'Economy' AND is_sufficient
        GROUP BY airline
        ORDER BY median_pct_above
        """
    ).df()
    top = df.iloc[0]
    priciest = df.iloc[-1]

    fig, ax = plt.subplots(figsize=(10, 5))
    colours = [BLUE if a == top.airline else GREY for a in df.airline]
    ax.barh(df.airline, df.median_pct_above, color=colours, height=0.6)
    for y, row in enumerate(df.itertuples()):
        ax.text(row.median_pct_above + 3, y,
                f"+{row.median_pct_above:.0f}%  ·  cheapest on {row.routes_cheapest} of {row.routes_ranked} routes",
                va="center", fontsize=9, color=TEXT)
    ax.invert_yaxis()
    ax.set_xlim(0, df.median_pct_above.max() * 1.6)
    ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"+{v:.0f}%"))
    ax.set_xlabel("Median fare above the cheapest airline on the same route (%, median across routes)")
    ax.grid(axis="y", visible=False)

    title = (
        f"{top.airline} is the cheapest economy airline on {top.routes_cheapest} of {top.routes_ranked} routes; "
        f"{priciest.airline} typically costs {1 + priciest.median_pct_above / 100:.1f}× as much"
    )
    subtitle = "Each airline's median economy fare compared with the cheapest airline on the same route."
    return finish(fig, title, subtitle, "q2_airline_vs_cheapest")


def cheapest_by_window(con: duckdb.DuckDBPyConnection) -> Path:
    df = con.execute(
        """
        SELECT booking_window, airline, count(*) AS routes
        FROM q2_airline_by_window
        WHERE cabin_class = 'Economy' AND window_rank = 1
        GROUP BY booking_window, airline
        """
    ).df()
    windows = ["31-49", "15-30", "04-14", "01-03"]  # far out -> last minute
    labels = ["31–49 days", "15–30 days", "4–14 days", "1–3 days"]

    def wins(airline: str | None) -> list[int]:
        if airline is None:
            part = df[~df.airline.isin(["AirAsia", "IndiGo"])]
        else:
            part = df[df.airline == airline]
        return [int(part[part.booking_window == w].routes.sum()) for w in windows]

    series = [("AirAsia", BLUE, wins("AirAsia")), ("IndiGo", ORANGE, wins("IndiGo")),
              ("Other airlines", GREY, wins(None))]

    fig, ax = plt.subplots(figsize=(10, 5.2))
    width = 0.26
    for i, (name, colour, values) in enumerate(series):
        xs = [x + (i - 1) * (width + 0.02) for x in range(len(windows))]
        ax.bar(xs, values, width=width, color=colour, label=name)
        for x, v in zip(xs, values):
            if v:
                ax.text(x, v + 0.4, str(v), ha="center", fontsize=8.5, color=TEXT)
    ax.set_xticks(range(len(windows)), labels)
    ax.set_xlabel("Booking window (days before departure)")
    ax.set_ylabel("Routes where cheapest (of 30)")
    ax.set_ylim(0, 33)
    ax.grid(axis="x", visible=False)
    ax.legend(loc="upper right")

    aa, ig = series[0][2], series[1][2]
    title = (
        f"AirAsia is cheapest when you book ahead ({aa[1]} of 30 routes at 15–30 days), "
        f"but in the last 3 days IndiGo is cheapest on {ig[3]}"
    )
    subtitle = "Cheapest airline by median economy fare within each booking window. Ties count for both airlines."
    return finish(fig, title, subtitle, "q2_cheapest_airline_by_window")


# --- Q3 ------------------------------------------------------------------------


def departure_time(con: duckdb.DuckDBPyConnection) -> Path:
    df = con.execute(
        """
        SELECT
            cabin_class,
            bucket_label,
            bucket_order,
            median(vs_best_pct)              AS median_vs_best,
            count(*) FILTER (WHERE rank = 1) AS routes_cheapest,
            count(*)                         AS routes_ranked
        FROM q3_departure_time
        WHERE is_sufficient
        GROUP BY cabin_class, bucket_label, bucket_order
        -- a slot ranked on under 5 routes is too thin to summarise nationally
        HAVING count(*) >= 5
        ORDER BY cabin_class DESC, bucket_order
        """
    ).df()
    labels = (
        con.execute("SELECT DISTINCT bucket_order, bucket_label FROM q3_departure_time ORDER BY 1")
        .df()
        .bucket_label.tolist()
    )

    fig, axes = plt.subplots(1, 2, figsize=(11, 5), sharey=True)
    for ax, cls in zip(axes, ["Economy", "Business"]):
        part = df[df.cabin_class == cls]
        ys = part.bucket_order - 1
        ax.barh(ys, part.median_vs_best, color=BLUE, height=0.6)
        for y, row in zip(ys, part.itertuples()):
            ax.text(row.median_vs_best + 0.8, y,
                    f"+{row.median_vs_best:.0f}%  (cheapest on {row.routes_cheapest}/{row.routes_ranked})",
                    va="center", fontsize=8.5, color=TEXT)
        if len(part) < len(labels):
            for y in set(range(len(labels))) - set(ys):
                ax.text(0.8, y, "not enough data", va="center", fontsize=8.5, color=TEXT_2)
        ax.set_yticks(range(len(labels)), labels)
        ax.set_xlim(0, df.median_vs_best.max() * 1.9)
        ax.set_title(cls, loc="left", fontsize=11)
        ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"+{v:.0f}%"))
        ax.set_xlabel("Median fare above the cheapest time slot\non the same route (%, median across routes)")
        ax.grid(axis="y", visible=False)
    axes[0].invert_yaxis()

    eco = df[df.cabin_class == "Economy"].set_index("bucket_label")
    dearest = eco.median_vs_best.idxmax()
    title = (
        f"{dearest.split(' (')[0]} flights are the dearest: a median "
        f"{eco.median_vs_best.max():.0f}% above the cheapest slot on the same economy route"
    )
    subtitle = (
        "Late night is often cheapest but has few flights, so it is ranked only where it has 30+ fares "
        f"({int(eco.loc[eco.index.str.startswith('Late'), 'routes_ranked'].iloc[0])} economy routes)."
    )
    return finish(fig, title, subtitle, "q3_departure_time")


# --- Q4 ------------------------------------------------------------------------


def stops_fare(con: duckdb.DuckDBPyConnection) -> Path:
    df = con.execute(
        """
        SELECT
            route,
            max(median_fare) FILTER (WHERE stops = 0) AS nonstop,
            max(median_fare) FILTER (WHERE stops = 1) AS one_stop,
            max(vs_nonstop_pct) FILTER (WHERE stops = 1) AS one_stop_pct
        FROM q4_stops
        WHERE cabin_class = 'Economy' AND is_sufficient
        GROUP BY route
        HAVING nonstop IS NOT NULL AND one_stop IS NOT NULL
        ORDER BY one_stop_pct
        """
    ).df()
    within = con.execute(
        "SELECT count(*), count(*) FILTER (WHERE nonstop_cheaper) "
        "FROM q4_stops_within_airline WHERE cabin_class = 'Economy'"
    ).fetchone()

    fig, ax = plt.subplots(figsize=(10, 8.5))
    ys = range(len(df))
    ax.hlines(ys, df.nonstop, df.one_stop, color=GRID, linewidth=2, zorder=1)
    ax.scatter(df.nonstop, ys, s=55, color=BLUE, zorder=3, label="Non-stop", edgecolor="white", linewidth=1.5)
    ax.scatter(df.one_stop, ys, s=55, color=ORANGE, zorder=3, label="1 stop", edgecolor="white", linewidth=1.5)
    ax.set_yticks(list(ys), [arrow(r) for r in df.route], fontsize=8)
    ax.xaxis.set_major_formatter(rupees)
    ax.set_xlabel("Median economy fare (₹)")
    ax.set_xlim(0, df[["nonstop", "one_stop"]].max().max() * 1.08)
    ax.grid(axis="y", visible=False)
    ax.legend(loc="lower right")

    cheaper = int((df.one_stop > df.nonstop).sum())
    title = (
        f"Non-stop is cheaper than 1-stop on {cheaper} of {len(df)} economy routes; "
        f"a connection typically costs {df.one_stop_pct.median():.0f}% more"
    )
    subtitle = (
        f"Not just airline mix: within the same airline and route, non-stop is cheaper in "
        f"{within[1]} of {within[0]} comparisons."
    )
    return finish(fig, title, subtitle, "q4_stops_fare")


def stops_per_hour(con: duckdb.DuckDBPyConnection) -> Path:
    df = con.execute(
        """
        SELECT
            stops_label,
            stops,
            median(median_fare)          AS fare,
            median(median_fare_per_hour) AS per_hour,
            median(median_hours)         AS hours
        FROM q4_stops
        WHERE cabin_class = 'Economy' AND is_sufficient
        GROUP BY stops_label, stops
        ORDER BY stops
        """
    ).df()

    fig, axes = plt.subplots(1, 2, figsize=(10, 4.6))
    for ax, col, xlabel in [
        (axes[0], "fare", "Median fare (₹, median across routes)"),
        (axes[1], "per_hour", "Median fare per hour of travel (₹/hour)"),
    ]:
        ax.barh(df.stops_label, df[col], color=BLUE, height=0.55)
        for y, v in enumerate(df[col]):
            ax.text(v * 1.02, y, inr(v), va="center", fontsize=9, color=TEXT)
        ax.set_xlim(0, df[col].max() * 1.25)
        ax.xaxis.set_major_locator(MaxNLocator(5))
        ax.xaxis.set_major_formatter(rupees)
        ax.set_xlabel(xlabel)
        ax.grid(axis="y", visible=False)
        ax.invert_yaxis()

    ns, one = df.iloc[0], df.iloc[1]
    title = (
        f"Per hour, a 1-stop trip looks {ns.per_hour / one.per_hour:.0f}× cheaper than non-stop "
        f"— only because it takes {one.hours / ns.hours:.0f}× longer"
    )
    subtitle = (
        f"Economy: non-stop median {ns.hours:.1f} h, 1 stop {one.hours:.1f} h. "
        "Fare per hour is a fairness lens, not a reason to take a longer trip."
    )
    return finish(fig, title, subtitle, "q4_stops_fare_per_hour")


# --- Q5 ------------------------------------------------------------------------


def day_of_week(con: duckdb.DuckDBPyConnection) -> Path:
    df = con.execute(
        "SELECT cabin_class, travel_weekday, day_order, routes_ranked, routes_cheapest, "
        "median_vs_week_avg_pct AS pct, p25_vs_week_avg_pct AS p25, p75_vs_week_avg_pct AS p75 "
        "FROM q5_day_of_week_summary ORDER BY day_order"
    ).df()

    fig, axes = plt.subplots(1, 2, figsize=(11, 5), sharey=True, sharex=True)
    lo, hi = df.p25.min() - 1.5, df.p75.max() + 4.5
    for ax, cls in zip(axes, ["Economy", "Business"]):
        part = df[df.cabin_class == cls].reset_index(drop=True)
        colours = [BLUE if v < 0 else ORANGE if v > 0 else GREY for v in part.pct]
        ax.barh(part.index, part.pct, color=colours, height=0.6)
        ax.hlines(part.index, part.p25, part.p75, color=TEXT_2, linewidth=1)
        for y, row in part.iterrows():
            pct_text = f"{row.pct:+.1f}%" if row.pct else "0.0%"
            ax.text(max(row.p75, 0) + 0.3, y,
                    f"{pct_text}  (cheapest on {row.routes_cheapest}/{row.routes_ranked})",
                    va="center", fontsize=8.5, color=TEXT)
        ax.axvline(0, color=TEXT_2, linewidth=0.8)
        ax.set_yticks(part.index, part.travel_weekday)
        ax.set_xlim(lo, hi)
        ax.set_title(cls, loc="left", fontsize=11)
        ax.xaxis.set_major_formatter(percent)
        ax.set_xlabel("Fare vs that week's average on the same route\n(%, median across routes; line = middle 50% of routes)")
        ax.grid(axis="y", visible=False)
    axes[0].invert_yaxis()

    eco = df[df.cabin_class == "Economy"].set_index("travel_weekday")
    bus = df[df.cabin_class == "Business"]
    cheap = eco.pct.nsmallest(2)
    dear = eco.pct.idxmax()
    title = (
        f"Economy: {cheap.index[0]} and {cheap.index[1]} flights are about {abs(cheap.mean()):.1f}% below "
        f"the weekly average; {dear} is the dearest day ({eco.pct.max():+.1f}%)"
    )
    subtitle = (
        f"Business fares barely change by weekday (median within ±{bus.pct.abs().max():.1f}% every day). "
        "Each date's median is divided by its centred 7-day average, so the booking-curve trend cancels out."
    )
    return finish(fig, title, subtitle, "q5_day_of_week")


# --- Q6 ------------------------------------------------------------------------


def fare_per_hour(con: duckdb.DuckDBPyConnection) -> Path:
    df = con.execute(
        "SELECT route, median_flight_hours, median_fare, median_fare_per_hour, rank_by_fare "
        "FROM q6_fare_per_hour WHERE cabin_class = 'Economy' AND is_sufficient "
        "ORDER BY median_fare_per_hour"
    ).df()
    r = df.median_flight_hours.corr(df.median_fare_per_hour)
    top6_delhi = int(df.head(6).route.str.contains("DEL").sum())

    fig, ax = plt.subplots(figsize=(10, 9))
    ys = range(len(df))
    ax.barh(list(ys), df.median_fare_per_hour, color=BLUE, height=0.65)
    for y, row in zip(ys, df.itertuples()):
        ax.text(row.median_fare_per_hour + 25, y,
                f"{inr(row.median_fare_per_hour)}/h  ·  {inr(row.median_fare)} for {row.median_flight_hours:.1f} h"
                f"  ·  #{row.rank_by_fare} by fare",
                va="center", fontsize=7.5, color=TEXT)
    ax.set_yticks(list(ys), [arrow(x) for x in df.route], fontsize=8)
    ax.invert_yaxis()
    ax.set_xlim(0, df.median_fare_per_hour.max() * 1.75)
    ax.xaxis.set_major_formatter(rupees)
    ax.set_xlabel("Median economy fare per hour of flight, non-stop only (₹/hour)")
    ax.grid(axis="y", visible=False)

    best, worst = df.iloc[0], df.iloc[-1]
    title = (
        f"Per hour in the air, {arrow(best.route)} is the best value ({inr(best.median_fare_per_hour)}/h) and "
        f"{arrow(worst.route)} the worst ({inr(worst.median_fare_per_hour)}/h, "
        f"{worst.median_fare_per_hour / best.median_fare_per_hour:.1f}×)"
    )
    subtitle = (
        f"{'All 6' if top6_delhi == 6 else f'{top6_delhi} of the 6'} best-value routes touch Delhi. "
        "Flight length barely explains it "
        f"(correlation r = {r:.2f}); '#n by fare' shows how the plain-fare ranking differs."
    )
    return finish(fig, title, subtitle, "q6_fare_per_hour")


def class_premium(con: duckdb.DuckDBPyConnection) -> Path:
    df = con.execute(
        "SELECT airline, booking_window, median_premium_x AS x, p25_premium_x AS p25, "
        "p75_premium_x AS p75, median_premium_rupees AS rupees, routes "
        "FROM q6_class_premium_summary "
        "WHERE stops_scope = 'All itineraries' AND booking_window <> 'All'"
    ).df()
    windows = ["31-49", "15-30", "04-14", "01-03"]  # far out -> last minute
    labels = ["31–49 days", "15–30 days", "4–14 days", "1–3 days"]

    fig, ax = plt.subplots(figsize=(10, 5.4))
    series = [("Air India", BLUE), ("Vistara", ORANGE)]
    end_values = {a: df[(df.airline == a) & (df.booking_window == windows[-1])].x.iloc[0] for a, _ in series}
    for i, (airline, colour) in enumerate(series):
        part = df[df.airline == airline].set_index("booking_window").loc[windows]
        xs = [x + (i - 0.5) * 0.12 for x in range(len(windows))]
        ax.vlines(xs, part.p25, part.p75, color=colour, linewidth=1.5, alpha=0.6)
        ax.plot(xs, part.x, color=colour, linewidth=2, marker="o", markersize=8,
                markeredgecolor="white", markeredgewidth=1.5, label=airline)
        # End labels: nudge the higher series up and the lower one down so they never touch.
        nudge = 0.45 if part.x.iloc[-1] >= max(end_values.values()) else -0.45
        ax.text(xs[-1] + 0.1, part.x.iloc[-1] + nudge, f"{airline} {part.x.iloc[-1]:.1f}×",
                va="center", fontsize=9, color=TEXT)
        ax.text(xs[0] - 0.12, part.x.iloc[0], f"{part.x.iloc[0]:.1f}×", ha="right",
                va="center", fontsize=9, color=TEXT)
    ax.set_xticks(range(len(windows)), labels)
    ax.set_xlim(-0.5, len(windows) - 0.2)
    ax.set_ylim(0, df.p75.max() * 1.1)
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:.0f}×"))
    ax.set_xlabel("Booking window (days before departure)")
    ax.set_ylabel("Business median ÷ economy median\n(same airline and route; × economy fare)")
    ax.grid(axis="x", visible=False)
    ax.legend(loc="upper right")

    early = df[df.booking_window == "31-49"].x
    late = df[df.booking_window == "01-03"].x
    title = (
        f"Business costs {early.min():.0f}–{early.max():.0f}× economy when booked a month ahead, "
        f"but only about {late.mean():.0f}× in the last 3 days"
    )
    subtitle = (
        "Economy fares triple near departure while business barely moves; in rupees the gap stays "
        f"about ₹{df.rupees.min() / 1000:.0f}k–{df.rupees.max() / 1000:.0f}k. Vertical line = middle 50% of routes."
    )
    return finish(fig, title, subtitle, "q6_business_premium")


# --- Q7 ------------------------------------------------------------------------


def confounding_demo(con: duckdb.DuckDBPyConnection) -> Path:
    levels = con.execute("SELECT * FROM q7_confounding_levels ORDER BY level_order").df()
    mix = con.execute("SELECT slot, business_share_pct FROM q7_class_mix").df()
    within = levels[levels.level_order == 4].iloc[0]
    pooled = levels[levels.level_order <= 3].reset_index(drop=True)

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4.8), gridspec_kw={"width_ratios": [1.25, 1]})

    # Left: % gap at each level of the comparison.
    colours = [ORANGE if lvl == 1 else BLUE for lvl in pooled.level_order]
    ax1.barh(pooled.index, pooled.diff_pct, color=colours, height=0.55)
    for y, row in pooled.iterrows():
        side = "right" if row.diff_pct < 0 else "left"
        ax1.text(row.diff_pct + (-0.3 if row.diff_pct < 0 else 0.3), y,
                 f"{row.diff_pct:+.1f}%\n{inr(row.median_early)} vs {inr(row.median_night)}",
                 ha=side, va="center", fontsize=8.5, color=TEXT)
    ax1.axvline(0, color=TEXT_2, linewidth=0.8)
    ax1.set_yticks(pooled.index, ["Naive:\nall fares pooled", "Within class:\nEconomy", "Within class:\nBusiness"])
    ax1.invert_yaxis()
    ax1.set_xlim(pooled.diff_pct.min() * 1.9, pooled.diff_pct.max() * 2.2)
    ax1.xaxis.set_major_formatter(percent)
    ax1.set_xlabel("Early-morning median vs night median (%)\n← early morning cheaper    early morning dearer →")
    ax1.grid(axis="y", visible=False)

    # Right: outcome of the comparison in each route + class cell.
    outcomes = [
        ("Early morning dearer", int(within.cells_early_dearer), BLUE),
        ("Tie", int(within.cells_tied), GREY),
        ("Early morning cheaper", int(within.cells_early_cheaper), ORANGE),
    ]
    ax2.barh(range(3), [n for _, n, _ in outcomes], color=[c for *_, c in outcomes], height=0.55)
    for y, (label, n, _) in enumerate(outcomes):
        ax2.text(n + 0.6, y, str(n), va="center", fontsize=9, color=TEXT)
    ax2.set_yticks(range(3), [label for label, *_ in outcomes])
    ax2.invert_yaxis()
    ax2.set_xlim(0, max(n for _, n, _ in outcomes) * 1.25)
    ax2.set_xlabel(f"Route + class cells (of {int(within.cells)})")
    ax2.set_title("Within route + class", loc="left", fontsize=11)
    ax2.grid(axis="y", visible=False)

    naive = pooled.iloc[0]
    shares = dict(zip(mix.slot.str.split(" \\(").str[0], mix.business_share_pct))
    title = (
        f"Early-morning flights look {abs(naive.diff_pct):.0f}% cheaper than night flights overall, "
        f"but within the same route and class they are dearer in {int(within.cells_early_dearer)} "
        f"of {int(within.cells)} cases"
    )
    subtitle = (
        f"Night has more business-class fares ({shares['Night']:.0f}% vs {shares['Early morning']:.0f}%), "
        "which lifts its pooled median. Class mix, not time of day, made early morning look cheap."
    )
    return finish(fig, title, subtitle, "q7_confounding_demo")


def make_all(con: duckdb.DuckDBPyConnection) -> list[Path]:
    CHART_DIR.mkdir(exist_ok=True)
    return [
        booking_curve_example(con),
        savings_by_route(con),
        airline_premium(con),
        cheapest_by_window(con),
        departure_time(con),
        stops_fare(con),
        stops_per_hour(con),
        day_of_week(con),
        fare_per_hour(con),
        class_premium(con),
        confounding_demo(con),
    ]
