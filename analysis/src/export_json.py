"""Write the JSON data contract (SPEC section 10) into web/public/data/.

Usage:
    python analysis/src/export_json.py      # make export

Runs sql/40_exports.sql, which builds the export_* tables, and writes:
    routes.json                       every route x class, available or not
    route/{FROM}-{TO}-{class}.json    one per available route + class
    insights.json                     3-5 national headline findings
    model.json                        regression effects in % and ₹

Division of labour
    SQL (40_exports.sql)  every number and every rule: coverage, the
                          minimum-sample rule, confidence, which facts make a
                          headline.
    this script           reshapes rows into the JSON documents and writes the
                          plain-English wording (caveats, confidence notes,
                          insight sentences) from those numbers. It computes
                          no statistics.
    contract              analysis/schemas/data_contract.schema.json, checked
                          by tests/test_export.py (and mirrored by zod in web/).

The output is deterministic (no timestamps, fixed order), so re-running
`make export` on unchanged data leaves git clean.
"""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

import duckdb

ANALYSIS_DIR = Path(__file__).resolve().parents[1]
DB_PATH = ANALYSIS_DIR / "data" / "when2fly.duckdb"
SQL_FILE = ANALYSIS_DIR / "sql" / "40_exports.sql"
OUT_DIR = ANALYSIS_DIR.parent / "web" / "public" / "data"

SCHEMA_VERSION = 1
SOURCE = "EaseMyTrip one-way fares (Kaggle: Flight Price Prediction, Shubham Bathwal)"

# Tables 40_exports.sql reads; built by `make analysis` (q1-q7) and `make model` (q8).
REQUIRED_TABLES = [
    "fares", "q1_best_window", "q1_curve_daily", "q1_steepest_jump", "q2_airline_by_route",
    "q3_departure_time", "q4_stops", "q5_day_of_week", "q8_model_effects", "q8_model_fit",
    "q8_model_robustness",
]

# What has changed since the 2022 data (for caveats). Not data: wording.
AIRLINE_CHANGES = {
    "Go First": "Go First stopped flying in 2023",
    "Vistara": "Vistara merged into Air India in 2024",
    "AirAsia": "AirAsia India merged into Air India Express in 2024",
}

FACTOR_TITLES = {
    "days_left": "How far ahead you book",
    "airline": "Airline",
    "stops": "Stops",
    "departure_time": "Departure time",
    "weekday": "Day of the week you fly",
    "route": "Route",
}

UNAVAILABLE_REASONS = {
    "no_fares": "No fares for this route and class in the data.",
    "no_best_window": "Too few fares on most booking days to find a best window.",
    "too_few_fares": "Fewer than 30 fares in the best window or in the last 3 days.",
}


# --- formatting ------------------------------------------------------------------


def indian(n: int) -> str:
    """Indian digit grouping: 8,575 / 2,06,670 / 1,23,45,678."""
    sign, digits = ("-" if n < 0 else ""), str(abs(int(n)))
    head, tail = digits[:-3], digits[-3:]
    groups = []
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    return sign + ",".join(([head] if head else []) + groups + [tail])


def inr(amount: float, nearest: int = 1) -> str:
    """Rupees, optionally rounded to the nearest 10 / 100: ₹8,600."""
    return "₹" + indian(round(amount / nearest) * nearest)


def pct(value: float) -> str:
    return f"{round(value):d}%"


def days_list(days: list[int]) -> str:
    text = ", ".join(str(d) for d in days[:-1])
    return f"{text} and {days[-1]}" if text else str(days[0])


def of(k: int, total: int) -> str:
    """'all 30' or '21 of 30'."""
    return f"all {total}" if k == total else f"{k} of {total}"


# --- data access -----------------------------------------------------------------


def records(con: duckdb.DuckDBPyConnection, sql: str) -> list[dict]:
    """Rows as dicts. DuckDB returns NULL as None, so no NaN can reach JSON."""
    cur = con.execute(sql)
    cols = [d[0] for d in cur.description]
    return [dict(zip(cols, row)) for row in cur.fetchall()]


def by_route_class(rows: list[dict]) -> dict[tuple[str, str], list[dict]]:
    groups: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for row in rows:
        groups[(row.pop("route"), row.pop("cabin_class"))].append(row)
    return groups


def check_inputs(con: duckdb.DuckDBPyConnection) -> None:
    found = {t for (t,) in con.execute("SELECT table_name FROM information_schema.tables").fetchall()}
    missing = [t for t in REQUIRED_TABLES if t not in found]
    if missing:
        raise SystemExit(
            f"Missing tables {missing}: run `make load`, `make analysis` and `make model` first."
        )


# --- documents -------------------------------------------------------------------


def meta_block(m: dict) -> dict:
    return {
        "schema_version": SCHEMA_VERSION,
        "source": SOURCE,
        "scraped_on": m["scraped_on"].isoformat(),
        "travel_dates": {
            "from": m["first_travel_date"].isoformat(),
            "to": m["last_travel_date"].isoformat(),
        },
        "min_sample": m["min_sample"],
    }


def confidence_note(s: dict) -> str:
    best, last = indian(s["n_best"]), indian(s["n_last_minute"])
    if s["confidence"] == "high":
        return (
            f"High: {best} fares in the best window and {last} in the last 3 days, and "
            "the middle half of the two groups of fares do not overlap."
        )
    if s["confidence"] == "medium":
        return (
            f"Medium: the typical fare is lower in the best window ({best} fares) than in "
            f"the last 3 days ({last} fares), but the two price ranges overlap, so a saving "
            "is likely, not certain."
        )
    return (
        f"Low: fares in the last 3 days ({last} fares) were not higher than in the best "
        f"window ({best} fares). On this route, booking early did not save money."
    )


def route_caveats(s: dict, m: dict) -> list[str]:
    caveats = [
        f"Based on {indian(s['sample_size'])} one-way fares from one booking site "
        f"(EaseMyTrip), all seen on {m['scraped_on']:%d %b %Y} for travel between "
        f"{m['first_travel_date']:%d %b} and {m['last_travel_date']:%d %b %Y}. "
        "Today's prices will differ.",
        "Each 'days ahead' value is a different travel date seen on the same day, "
        "not one ticket tracked over time.",
    ]
    if s["confidence"] == "low":
        caveats.append(
            "The best window only looks at 4 or more days ahead. On this route the last "
            "3 days were cheaper still, so booking early did not save money."
        )
    elif s["confidence"] == "medium":
        caveats.append(
            "Best-window and last-minute fares overlap a lot on this route, so the "
            "saving is typical, not guaranteed."
        )
    if s["to_day"] == m["last_day"]:
        caveats.append(
            f"The data stops at {m['last_day']} days ahead, so the best window may "
            "extend further."
        )
    thin = s["thin_days"]
    if len(thin) == 1:
        caveats.append(
            f"Day {thin[0]} before departure had fewer than {m['min_sample']} fares and "
            "is shown as not enough data."
        )
    elif thin:
        caveats.append(
            f"{len(thin)} booking days (days {days_list(thin)} before departure) had fewer "
            f"than {m['min_sample']} fares and are shown as not enough data."
        )
    changed = [AIRLINE_CHANGES[a] for a in s["airlines"] if a in AIRLINE_CHANGES]
    if changed:
        caveats.append(
            "Airline results are from 2022: " + "; ".join(changed) + "."
        )
    if s["cabin_class"] == "Business":
        caveats.append(
            f"Only {' and '.join(s['airlines'])} sold business class on this route."
        )
    caveats.append(
        "Departure time and stops compare all airlines together, so part of a gap "
        "can come from which airlines fly at that time or with a stop."
    )
    caveats.append(
        "Day-of-week figures are % above or below a typical day in the same week, "
        "which removes the booking-window effect; they rest on 7 weeks of travel dates."
    )
    return caveats


def route_document(rc: dict, s: dict, parts: dict[str, list[dict]], m: dict) -> dict:
    s = {**s, "cabin_class": rc["cabin_class"]}
    return {
        "meta": meta_block(m),
        "route": {
            "from": rc["from_code"],
            "to": rc["to_code"],
            "from_city": rc["from_city"],
            "to_city": rc["to_city"],
            "cabin_class": rc["class_slug"],
        },
        "summary": {
            "best_window": {"from_day": s["from_day"], "to_day": s["to_day"]},
            "median_fare_best": s["median_fare_best"],
            "median_fare_last_minute": s["median_fare_last_minute"],
            "savings_rupees": s["savings_rupees"],
            "savings_pct": s["savings_pct"],
            "confidence": s["confidence"],
            "confidence_note": confidence_note(s),
            "sample_size": s["sample_size"],
            "n_best": s["n_best"],
            "n_last_minute": s["n_last_minute"],
        },
        **parts,
        "caveats": route_caveats(s, m),
    }


def routes_document(route_classes: list[dict], summaries: dict, m: dict) -> dict:
    cities = sorted({(rc["from_code"], rc["from_city"]) for rc in route_classes}, key=lambda c: c[1])
    routes: dict[tuple[str, str], dict] = {}
    for rc in route_classes:
        route = routes.setdefault((rc["from_code"], rc["to_code"]), {
            "from": rc["from_code"],
            "to": rc["to_code"],
            "from_city": rc["from_city"],
            "to_city": rc["to_city"],
            "classes": [],
        })
        s = summaries.get((rc["route"], rc["cabin_class"]))
        route["classes"].append({
            "cabin_class": rc["class_slug"],
            "available": rc["available"],
            "sample_size": rc["n_fares"],
            "file": rc["file_path"],
            "best_window": {"from_day": s["from_day"], "to_day": s["to_day"]} if s else None,
            "savings_rupees": s["savings_rupees"] if s else None,
            "savings_pct": s["savings_pct"] if s else None,
            "confidence": s["confidence"] if s else None,
            "reason": None if rc["available"] else UNAVAILABLE_REASONS[rc["unavailable_reason"]],
        })
    return {
        "meta": meta_block(m),
        "cities": [{"code": code, "name": name} for code, name in cities],
        "routes": list(routes.values()),
    }


def insights_document(f: dict, m: dict) -> dict:
    """National headlines. Every number comes from export_insight_facts."""
    window_start = f["book_median_window_start"]
    jump_to = f["jump_typical_to_day"]
    slot_name, slot_times = f["slot_label"].removesuffix(")").split(" (")
    slot_cheapest = (
        "never the cheapest slot on any"
        if f["slot_routes_cheapest"] == 0
        else f"the cheapest slot on only {f['slot_routes_cheapest']}"
    )
    insights = [
        {
            "id": "book_ahead_economy",
            "headline": f"Book economy about {round(window_start / 7)} weeks ahead",
            "detail": (
                f"On {of(f['book_routes_clear'], f['book_routes'])} routes, economy fares in the "
                "best booking window were clearly lower than in the last 3 days, by a typical "
                f"{pct(f['book_median_savings_pct'])} (about "
                f"{inr(f['book_median_savings_rupees'], 100)} a ticket). The best window starts "
                f"a median {round(window_start)} days before departure."
            ),
            "stat": {"value": round(f["book_median_savings_pct"]), "unit": "%",
                     "label": "typical saving vs the last 3 days"},
            "cabin_class": "economy",
            "routes_with_finding": f["book_routes_clear"],
            "routes_total": f["book_routes"],
            "sample_size": f["book_fares"],
            "source": "analysis/sql/30_booking_curve.sql",
        },
        {
            "id": "steepest_jump_economy",
            "headline": f"Economy fares jump about {round((jump_to + 7) / 7)} weeks before departure",
            "detail": (
                f"On {of(f['jump_routes_near_typical'], f['jump_routes'])} routes, the steepest "
                f"weekly rise comes between about {jump_to + 7} and {jump_to} days before "
                f"departure (give or take a day). In the steepest week the typical fare rises "
                f"{pct(f['jump_median_pct'])}, about {inr(f['jump_median_rupees'], 100)}."
            ),
            "stat": {"value": round(f["jump_median_pct"]), "unit": "%",
                     "label": "rise in the steepest week"},
            "cabin_class": "economy",
            "routes_with_finding": f["jump_routes_near_typical"],
            "routes_total": f["jump_routes"],
            "sample_size": f["book_fares"],
            "source": "analysis/sql/30_booking_curve.sql",
        },
        {
            "id": "nonstop_cheaper",
            "headline": "Non-stop is usually cheaper than 1 stop",
            "detail": (
                f"On {of(f['stops_routes_nonstop_cheaper'], f['stops_routes_compared'])} economy "
                "routes, the typical non-stop fare is lower than the 1-stop fare. 1-stop fares "
                f"are a typical {pct(f['stops_median_one_stop_pct'])} higher, for a longer trip."
            ),
            "stat": {"value": round(f["stops_median_one_stop_pct"]), "unit": "%",
                     "label": "more for 1 stop than non-stop"},
            "cabin_class": "economy",
            "routes_with_finding": f["stops_routes_nonstop_cheaper"],
            "routes_total": f["stops_routes_compared"],
            "sample_size": f["book_fares"],
            "source": "analysis/sql/33_stops.sql",
        },
        {
            "id": "dearest_departure_time",
            "headline": f"{slot_name} flights ({slot_times}) cost the most in economy",
            "detail": (
                f"{slot_name} departures are {slot_cheapest} of the {f['slot_routes_ranked']} "
                "routes, and cost a typical "
                f"{pct(f['slot_median_vs_best_pct'])} more than the cheapest time slot on the "
                "same route."
            ),
            "stat": {"value": round(f["slot_median_vs_best_pct"]), "unit": "%",
                     "label": "above the cheapest time slot"},
            "cabin_class": "economy",
            "routes_with_finding": f["slot_routes_ranked"] - f["slot_routes_cheapest"],
            "routes_total": f["slot_routes_ranked"],
            "sample_size": f["book_fares"],
            "source": "analysis/sql/32_departure_time.sql",
        },
        {
            "id": "business_timing",
            "headline": "In business class, timing matters much less",
            "detail": (
                f"Booking business early saves a typical {pct(f['biz_median_savings_pct'])} "
                f"(about {inr(f['biz_median_savings_rupees'], 100)}), against "
                f"{pct(f['book_median_savings_pct'])} in economy; the saving is smaller than "
                f"economy's on {of(f['biz_routes_smaller_than_economy'], f['biz_routes'])} "
                f"routes. It is clear-cut on only {f['biz_routes_clear']}, and on "
                f"{f['biz_routes_no_saving']} the last 3 days were cheaper."
            ),
            "stat": {"value": round(f["biz_median_savings_pct"]), "unit": "%",
                     "label": "typical business saving from booking early"},
            "cabin_class": "business",
            "routes_with_finding": f["biz_routes_smaller_than_economy"],
            "routes_total": f["biz_routes"],
            "sample_size": f["biz_fares"],
            "source": "analysis/sql/30_booking_curve.sql",
        },
    ]
    return {"meta": meta_block(m), "insights": insights}


def model_document(effects: list[dict], fits: list[dict], gap: dict, m: dict) -> dict:
    fit = {f["model_id"]: f for f in fits}
    econ, biz = fit["economy"], fit["business"]
    models = []
    for f in fits:
        factors: dict[str, dict] = {}
        for e in (e for e in effects if e["model_id"] == f["model_id"]):
            factor = factors.setdefault(e["factor"], {
                "factor": e["factor"],
                "title": FACTOR_TITLES[e["factor"]],
                "baseline_label": e["baseline_label"],
                "note": (
                    "From a companion model that holds a smooth booking curve constant, "
                    "because each days-ahead value is a single weekday in this data. The "
                    "range shows how far the estimate moves with the curve's flexibility."
                    if e["factor"] == "weekday" else None
                ),
                "effects": [],
            })
            factor["effects"].append({
                "level": e["level"],
                "label": e["label"],
                "is_baseline": e["is_baseline"],
                "n": e["n"],
                "sufficient": e["sufficient"],
                "pct": e["pct"],
                "ci_low": e["ci_low"],
                "ci_high": e["ci_high"],
                "rupees": e["rupees"],
                "significant": e["significant"],
                "spec_range": (
                    [e["spec_min_pct"], e["spec_max_pct"]] if e["spec_min_pct"] is not None else None
                ),
            })
        models.append({
            "id": f["model_id"],
            "cabin_class": f["model_id"],
            "n": f["n"],
            "r2": f["r2"],
            "holdout_r2": f["holdout_r2"],
            "median_abs_pct_error": f["median_abs_pct_error"],
            "median_fare": f["median_fare"],
            "factors": list(factors.values()),
        })

    weekend_points = econ["last_minute_pct"] - econ["last_minute_pct_weekday_held"]
    return {
        "meta": meta_block(m),
        "method": [
            "Each number is the typical % difference in fare against a baseline (the most "
            "common choice), with the other factors held equal: route, airline, departure "
            "time, stops and how far ahead you book.",
            "Economy and business are fitted separately (ordinary least squares on the log "
            "of the fare), because their booking curves differ completely.",
            f"₹ figures translate each % at the typical fare for that class "
            f"({inr(econ['median_fare'])} economy, {inr(biz['median_fare'])} business).",
            "Ranges are 95% confidence intervals that allow for the same flight being seen "
            "on many dates and for fares on the same travel date moving together.",
        ],
        "models": models,
        "class_gap": {
            "label": "Business class vs economy",
            "pct": gap["pct"],
            "ci_low": gap["ci_low"],
            "ci_high": gap["ci_high"],
            "times": gap["times"],
            "times_low": gap["times_low"],
            "times_high": gap["times_high"],
            "rupees_at_economy_median": gap["rupees_at_economy_median"],
            "economy_median_fare": gap["economy_median_fare"],
            "n": gap["n"],
            "note": (
                "From a model on both classes with the same route, airline, departure time, "
                "stops and booking window held equal."
            ),
        },
        "caveats": [
            "Association, not cause: each 'days ahead' value is a different travel date seen "
            "on one day, not one ticket tracked over time. Seats left, demand and holidays "
            "are not observed.",
            f"About {round(weekend_points)} points of the economy last-minute effect "
            f"(+{round(econ['last_minute_pct'])}%) is a weekend effect, because days 1–3 "
            "were a Friday to Sunday. With the weekday held constant it is "
            f"+{round(econ['last_minute_pct_weekday_held'])}%.",
            f"The model explains {round(100 * econ['r2'])}% of the variation in economy fares "
            f"and {round(100 * biz['r2'])}% in business, the same on fares it never saw. A "
            f"typical prediction is still off by {round(econ['median_abs_pct_error'])}% in "
            "economy, so it is not a fare quote.",
            "Fares are from 2022: " + "; ".join(AIRLINE_CHANGES.values())
            + ". Airline effects are historical.",
            "Not held equal: fare class, baggage and refund rules.",
        ],
    }


# --- run ---------------------------------------------------------------------------


def write(path: Path, doc: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(doc, ensure_ascii=False, indent=2, allow_nan=False)
    path.write_text(text + "\n", encoding="utf-8")


def run(out_dir: Path = OUT_DIR) -> list[Path]:
    con = duckdb.connect(str(DB_PATH))
    try:
        check_inputs(con)
        con.execute(SQL_FILE.read_text())
        m = records(con, "SELECT * FROM export_meta")[0]
        m["last_day"] = con.execute("SELECT getvariable('last_day')").fetchone()[0]
        route_classes = records(
            con,
            "SELECT route, from_code, from_city, to_code, to_city, cabin_class, class_slug, "
            "n_fares, available, unavailable_reason, file_path FROM export_route_classes "
            "ORDER BY from_city, to_city, class_order",
        )
        summaries = {
            (s.pop("route"), s.pop("cabin_class")): s
            for s in records(con, "SELECT * FROM export_summary")
        }
        parts = {
            "curve": by_route_class(records(con, """
                SELECT route, cabin_class, days_left, n, sufficient, median, p25, p75,
                       smoothed, in_best_window
                FROM export_curve ORDER BY route, cabin_class, days_left""")),
            "airlines": by_route_class(records(con, """
                SELECT route, cabin_class, airline, n, sufficient, median, p25, p75, rank,
                       vs_cheapest_pct, tag
                FROM export_airlines ORDER BY route, cabin_class, sort_order""")),
            "departure_times": by_route_class(records(con, """
                SELECT route, cabin_class, bucket, label, n, sufficient, median, p25, p75,
                       rank, vs_best_pct
                FROM export_departure_times ORDER BY route, cabin_class, bucket_order""")),
            "stops": by_route_class(records(con, """
                SELECT route, cabin_class, stops, label, n, sufficient, median, p25, p75,
                       median_hours, median_per_hour, vs_nonstop_pct
                FROM export_stops ORDER BY route, cabin_class, stops""")),
            "days_of_week": by_route_class(records(con, """
                SELECT route, cabin_class, day, n, n_dates, sufficient, vs_week_avg_pct, rank
                FROM export_days_of_week ORDER BY route, cabin_class, day_order""")),
        }
        facts = records(con, "SELECT * FROM export_insight_facts")[0]
        effects = records(con, """
            SELECT model_id, factor, level, label, baseline_label, is_baseline, n, sufficient,
                   pct, ci_low, ci_high, rupees, significant, spec_min_pct, spec_max_pct
            FROM export_model_effects ORDER BY model_id, factor_order, level_order""")
        fits = records(con, "SELECT * FROM export_model_fit ORDER BY model_id DESC")
        gap = records(con, "SELECT * FROM export_model_class_gap")[0]
    finally:
        con.close()

    # Remove old route files first, so a route that lost its data cannot linger.
    route_dir = out_dir / "route"
    for old in route_dir.glob("*.json"):
        old.unlink()

    written = []
    for rc in route_classes:
        if not rc["available"]:
            continue
        key = (rc["route"], rc["cabin_class"])
        doc = route_document(rc, summaries[key], {name: rows[key] for name, rows in parts.items()}, m)
        written.append(out_dir / rc["file_path"])
        write(written[-1], doc)
    for name, doc in [
        ("routes.json", routes_document(route_classes, summaries, m)),
        ("insights.json", insights_document(facts, m)),
        ("model.json", model_document(effects, fits, gap, m)),
    ]:
        written.append(out_dir / name)
        write(written[-1], doc)

    unavailable = sum(not rc["available"] for rc in route_classes)
    size_kb = sum(p.stat().st_size for p in written) / 1024
    print(
        f"Wrote {len(written)} files ({size_kb:,.0f} KB) to {out_dir.relative_to(ANALYSIS_DIR.parent)}/: "
        f"{len(written) - 3} route files, routes.json ({len(route_classes)} route x class, "
        f"{unavailable} unavailable), insights.json, model.json"
    )
    return written


if __name__ == "__main__":
    run()
