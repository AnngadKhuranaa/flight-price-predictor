"""The JSON data contract (SPEC section 10) in web/public/data/.

1. Every file validates against analysis/schemas/data_contract.schema.json
   (types, required fields, full grids, and the minimum-sample rule:
   sufficient <=> n >= 30, thin cells carry no statistics).
2. Rules a JSON Schema cannot express: cross-file consistency, the best
   window on the curve, savings arithmetic, ranking order, model baselines.
3. The files are up to date with the database (skipped without it).

The JSON is committed, so 1-2 run on a fresh clone and in CI without the
DuckDB file. Regenerate with `make export`.
"""

import json
import re
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

REPO = Path(__file__).resolve().parents[2]
DATA = REPO / "web" / "public" / "data"
CONTRACT = REPO / "analysis" / "schemas" / "data_contract.schema.json"
MIN_N = 30
LAST_DAY = 49
ROUTE_FILE = re.compile(r"^([A-Z]{3})-([A-Z]{3})-(economy|business)\.json$")


def load(path: Path):
    """Strict JSON: NaN / Infinity (which Python would accept) are rejected."""
    def reject(token):
        raise ValueError(f"{path.name}: {token} is not valid JSON")

    return json.loads(path.read_text(encoding="utf-8"), parse_constant=reject)


@pytest.fixture(scope="module", autouse=True)
def exported():
    if not (DATA / "routes.json").exists():
        pytest.skip("JSON not exported; run `make export` first")


@pytest.fixture(scope="module")
def contract():
    return load(CONTRACT)


@pytest.fixture(scope="module")
def routes():
    return load(DATA / "routes.json")


@pytest.fixture(scope="module")
def route_docs():
    return {p.name: load(p) for p in sorted((DATA / "route").glob("*.json"))}


def documents():
    """(document type, path) for every file the exporter writes."""
    yield "routes", DATA / "routes.json"
    yield "insights", DATA / "insights.json"
    yield "model", DATA / "model.json"
    for path in sorted((DATA / "route").glob("*.json")):
        yield "route", path


# --- 1. Schema ---------------------------------------------------------------------


def test_contract_is_a_valid_json_schema(contract):
    Draft202012Validator.check_schema(contract)


@pytest.mark.parametrize("doc_type, path", list(documents()), ids=lambda v: getattr(v, "name", v))
def test_file_matches_contract(contract, doc_type, path):
    validator = Draft202012Validator(
        {**contract, "$ref": f"#/$defs/{doc_type}"},
        format_checker=Draft202012Validator.FORMAT_CHECKER,
    )
    errors = sorted(validator.iter_errors(load(path)), key=lambda e: list(e.absolute_path))
    assert not errors, "\n".join(
        f"{'/'.join(map(str, e.absolute_path)) or '<root>'}: {e.message}" for e in errors[:10]
    )


# --- 2a. routes.json <-> route files --------------------------------------------------


def test_routes_cover_every_city_pair_and_class(routes):
    codes = {c["code"] for c in routes["cities"]}
    pairs = [(r["from"], r["to"]) for r in routes["routes"]]
    assert len(pairs) == len(set(pairs)), "duplicate route"
    assert set(pairs) == {(a, b) for a in codes for b in codes if a != b}
    for r in routes["routes"]:
        assert [c["cabin_class"] for c in r["classes"]] == ["economy", "business"]


def test_every_available_class_has_a_file_and_no_orphans(routes, route_docs):
    listed = {
        c["file"].removeprefix("route/")
        for r in routes["routes"] for c in r["classes"] if c["available"]
    }
    assert listed == set(route_docs), "routes.json and route/ disagree"


def test_route_file_names_match_contents(route_docs):
    for name, doc in route_docs.items():
        frm, to, cls = ROUTE_FILE.match(name).groups()
        assert (doc["route"]["from"], doc["route"]["to"], doc["route"]["cabin_class"]) == (frm, to, cls)


def test_index_repeats_route_summaries(routes, route_docs):
    for r in routes["routes"]:
        for c in r["classes"]:
            if not c["available"]:
                continue
            s = route_docs[c["file"].removeprefix("route/")]["summary"]
            assert c["best_window"] == s["best_window"]
            assert (c["savings_rupees"], c["savings_pct"], c["confidence"], c["sample_size"]) == (
                s["savings_rupees"], s["savings_pct"], s["confidence"], s["sample_size"]
            )


# --- 2b. Inside a route file ------------------------------------------------------------


def test_curve_has_every_day_once_in_order(route_docs):
    for name, doc in route_docs.items():
        assert [p["days_left"] for p in doc["curve"]] == list(range(1, LAST_DAY + 1)), name


def test_best_window_on_curve(route_docs):
    # The flagged days are exactly the window, all sufficient, and never days 1-3.
    for name, doc in route_docs.items():
        w = doc["summary"]["best_window"]
        flagged = [p["days_left"] for p in doc["curve"] if p["in_best_window"]]
        assert flagged == list(range(w["from_day"], w["to_day"] + 1)), name
        assert all(p["sufficient"] for p in doc["curve"] if p["in_best_window"]), name


def test_summary_arithmetic_and_confidence(route_docs):
    for name, doc in route_docs.items():
        s = doc["summary"]
        assert s["savings_rupees"] == s["median_fare_last_minute"] - s["median_fare_best"], name
        # savings_pct uses unrounded medians and is stored to 1 dp
        implied = 100 * s["savings_rupees"] / s["median_fare_last_minute"]
        assert abs(s["savings_pct"] - implied) < 0.1, name
        assert (s["confidence"] == "low") == (s["savings_rupees"] <= 0), name
        assert s["n_best"] + s["n_last_minute"] <= s["sample_size"], name


def test_rankings_follow_medians(route_docs):
    sections = {"airlines": "vs_cheapest_pct", "departure_times": "vs_best_pct"}
    for name, doc in route_docs.items():
        for section, gap in sections.items():
            ranked = sorted((c for c in doc[section] if c["sufficient"]), key=lambda c: c["rank"])
            assert ranked and ranked[0]["rank"] == 1, f"{name} {section}: no rank 1"
            medians = [c["median"] for c in ranked]
            assert medians == sorted(medians), f"{name} {section}: rank not by median"
            assert all(c[gap] == 0 for c in ranked if c["rank"] == 1), f"{name} {section}"


def test_airline_tags_follow_their_rules(route_docs):
    for name, doc in route_docs.items():
        for a in doc["airlines"]:
            if a["tag"] == "Usually cheapest":
                assert a["rank"] == 1, name
            if a["tag"] == "Premium":
                assert a["vs_cheapest_pct"] >= 100, name  # median at least 2x the cheapest


def test_fixed_grids_have_each_level_once(route_docs):
    for name, doc in route_docs.items():
        assert len({c["bucket"] for c in doc["departure_times"]}) == 6, name
        assert [c["stops"] for c in doc["stops"]] == [0, 1, 2], name
        assert len({c["day"] for c in doc["days_of_week"]}) == 7, name
        assert len({a["airline"] for a in doc["airlines"]}) == len(doc["airlines"]), name


def test_thin_cells_are_marked_not_dropped(route_docs):
    # The rule is in the schema; this checks the data actually exercises it,
    # so a regression that silently drops thin cells cannot pass unnoticed.
    thin = sum(
        not c["sufficient"]
        for doc in route_docs.values()
        for section in ("curve", "airlines", "departure_times", "stops")
        for c in doc[section]
    )
    empty = sum(c["n"] == 0 for doc in route_docs.values() for c in doc["curve"])
    assert thin > 0 and empty > 0


# --- 2c. insights.json and model.json ------------------------------------------------


def test_insights(routes):
    insights = load(DATA / "insights.json")["insights"]
    assert len({i["id"] for i in insights}) == len(insights)
    n_routes = len(routes["routes"])
    for i in insights:
        assert i["routes_with_finding"] <= i["routes_total"] <= n_routes, i["id"]
        # The big number is quoted in the sentence.
        assert f"{i['stat']['value']}{i['stat']['unit']}" in i["detail"], i["id"]


def test_model_effects():
    model = load(DATA / "model.json")
    for m in model["models"]:
        for factor in m["factors"]:
            baselines = [e for e in factor["effects"] if e["is_baseline"]]
            assert len(baselines) == 1, (m["id"], factor["factor"])
            assert baselines[0]["label"] == factor["baseline_label"]
            for e in factor["effects"]:
                if not e["sufficient"]:
                    continue
                assert e["ci_low"] <= e["pct"] <= e["ci_high"], (m["id"], e["label"])
                # ₹ = median fare x %, so same sign (allow rounding to ₹0)
                assert e["rupees"] * e["pct"] >= 0, (m["id"], e["label"])
                assert abs(e["rupees"] - m["median_fare"] * e["pct"] / 100) <= 1 + m["median_fare"] * 5e-5
                assert e["significant"] == (e["ci_low"] > 0 or e["ci_high"] < 0) or e["is_baseline"]
    gap = model["class_gap"]
    assert gap["times_low"] <= gap["times"] <= gap["times_high"]
    assert abs(gap["times"] - (1 + gap["pct"] / 100)) <= 0.05


# --- 3. Up to date with the database --------------------------------------------------


def test_json_matches_database(con, route_docs):
    """Stale-export guard: the files agree with q1_best_window in DuckDB."""
    rows = con.execute(
        "SELECT route, lower(cabin_class), from_day, to_day, n_best, n_last_minute, "
        "round(median_best)::INTEGER FROM q1_best_window WHERE is_sufficient"
    ).fetchall()
    assert len(rows) == len(route_docs)
    for route, cls, from_day, to_day, n_best, n_last, median_best in rows:
        s = route_docs[f"{route}-{cls}.json"]["summary"]
        assert (s["best_window"]["from_day"], s["best_window"]["to_day"], s["n_best"],
                s["n_last_minute"], s["median_fare_best"]) == (from_day, to_day, n_best, n_last,
                                                                median_best), route
