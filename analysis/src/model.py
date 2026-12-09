"""Q8: what drives fares? OLS of log(price), holding the other factors constant.

Usage:
    python analysis/src/model.py          # make model

Reads the q8_model_frame view (sql/37_model_frame.sql, re-run here so the
script stands alone), fits the models below and writes:
    exports/q8_model_effects.csv      every effect as % vs baseline, 95% CI, ₹
    exports/q8_model_fit.csv          fit statistics and residual diagnostics
    exports/q8_model_robustness.csv   checks on the main specification
    (the same three as DuckDB tables, for the JSON export)
    charts/q8_model_effects.png, q8_model_weekday.png, q8_model_diagnostics.png

Models (statsmodels OLS, dependent variable ln(price in ₹))
    economy, business   days-left bucket + airline + route + departure slot + stops
    pooled              the same on both classes + cabin class (gives the class effect)
    *_weekday           days left as a smooth spline + weekday + the same controls

Design decisions
    1. Economy and business are modelled SEPARATELY (business has 93k fares,
       plenty). Their booking curves differ completely, so a single model with
       a class dummy would force one days-left effect on both. The pooled model
       is kept only to state the business-vs-economy gap.
    2. Weekday lives in its own model. One scrape means each days-left value is
       one travel date and one weekday. Next to days-left BUCKETS, weekday
       dummies soak up the slope of the curve inside each bucket (Thursday and
       Friday come out +0% and +2% vs Monday that way, against +6% and +8%
       with a smooth curve; see the notebook). A smooth
       spline in days left cannot copy a 7-day cycle, so the weekday effect is
       identified cleanly. Its sensitivity to the spline's flexibility is
       reported (spec_min_pct / spec_max_pct).
    3. Standard errors are cluster-robust, two-way by flight code and travel
       date (also robust to unequal variance). The same flight is seen on up
       to 49 dates and all flights on a date share that date's demand, so
       fares are not independent: these SEs are 5-15x the plain
       heteroskedasticity-robust HC3 ones, which are reported alongside.
       The two-way variance is V(flight) + V(date) - V(flight x date) and can
       come out negative in finite samples; each effect therefore uses the
       largest of the two-way and the two one-way variances (conservative).
       Inference uses t with (number of dates - 1) = 48 degrees of freedom.
    4. Baseline of each factor = its most common level across all fares, so
       effects read "vs the typical flight": 31-49 days ahead, Vistara,
       DEL-BOM, Morning, 1 stop, Monday, Economy.
    5. Effects are reported as 100 * (exp(b) - 1) % and as ₹ at the median
       fare of the model's own sample (a rough translation: a % effect is
       worth more rupees on a dearer ticket).
"""

from __future__ import annotations

import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import statsmodels.formula.api as smf
from scipy import stats
from statsmodels.stats.diagnostic import het_breuschpagan
from statsmodels.stats.stattools import jarque_bera

ANALYSIS_DIR = Path(__file__).resolve().parents[1]
DB_PATH = ANALYSIS_DIR / "data" / "when2fly.duckdb"
SQL_FILE = ANALYSIS_DIR / "sql" / "37_model_frame.sql"
EXPORT_DIR = ANALYSIS_DIR / "exports"

MIN_N = 30                       # SPEC 7: minimum fares behind a level
SEED = 42                        # holdout split
SPLINE_DF = 8                    # days-left spline in the weekday models
# Sensitivity range for the weekday effects. Up to 12 df the spline's knots
# stay >= ~4 days apart and the weekday effects are stable; at 16 (knots ~3
# days apart) the curve starts chasing the weekly cycle itself, the same
# collinearity decision 2 avoids, so it is shown in the notebook but excluded.
SPLINE_DF_CHECKS = (4, 6, 8, 10, 12)

# Model-frame column -> factor name in the output tables.
FACTORS = {
    "days_left_bucket": "days_left",
    "airline": "airline",
    "route": "route",
    "dep_bucket": "departure_time",
    "stops_group": "stops",
    "travel_weekday": "weekday",
    "cabin_class": "class",
}
MAIN = ["days_left_bucket", "airline", "route", "dep_bucket", "stops_group"]
CONTROLS = MAIN[1:]  # everything except days left (spline replaces it)

LEVEL_ORDER = {
    "days_left_bucket": ["01-03", "04-07", "08-15", "16-21", "22-30", "31-49"],
    "dep_bucket": ["Late_Night", "Early_Morning", "Morning", "Afternoon", "Evening", "Night"],
    "stops_group": ["0", "1", "2+"],
    "travel_weekday": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
    "cabin_class": ["Economy", "Business"],
}
LABELS = {
    "days_left_bucket": {
        "01-03": "Booking 1–3 days ahead",
        "04-07": "Booking 4–7 days ahead",
        "08-15": "Booking 8–15 days ahead",
        "16-21": "Booking 16–21 days ahead",
        "22-30": "Booking 22–30 days ahead",
        "31-49": "Booking 31–49 days ahead",
    },
    "dep_bucket": {
        "Late_Night": "Late night (00:00-04:00)",
        "Early_Morning": "Early morning (04:01-08:00)",
        "Morning": "Morning (08:01-12:00)",
        "Afternoon": "Afternoon (12:01-16:00)",
        "Evening": "Evening (16:01-20:00)",
        "Night": "Night (20:01-23:59)",
    },
    "stops_group": {"0": "Non-stop", "1": "1 stop", "2+": "2+ stops"},
    "cabin_class": {"Economy": "Economy", "Business": "Business class"},
}


def label(col: str, level: str) -> str:
    return LABELS.get(col, {}).get(level, level)


@dataclass
class Spec:
    name: str
    cabin_class: str | None            # None = both classes
    factors: list[str]
    spline_df: int | None = None       # smooth days-left curve (weekday models)
    report: list[str] = field(default_factory=list)  # factors to export; [] = all

    def formula(self, baselines: dict[str, str], spline_df: int | None = None) -> str:
        terms = [f"C({c}, Treatment(reference={baselines[c]!r}))" for c in self.factors]
        df_ = spline_df or self.spline_df
        if df_:
            terms.insert(0, f"cr(days_left, df={df_}, constraints='center')")
        return "log_price ~ " + " + ".join(terms)


SPECS = [
    Spec("economy", "Economy", MAIN),
    Spec("business", "Business", MAIN),
    Spec("pooled", None, MAIN + ["cabin_class"]),
    Spec("economy_weekday", "Economy", CONTROLS + ["travel_weekday"], SPLINE_DF, ["travel_weekday"]),
    Spec("business_weekday", "Business", CONTROLS + ["travel_weekday"], SPLINE_DF, ["travel_weekday"]),
]


@dataclass
class Fitted:
    spec: Spec
    data: pd.DataFrame
    ols: object        # plain OLS results (point estimates, residuals)
    params: pd.Series
    se: pd.Series      # two-way clustered
    se_hc3: pd.Series
    ci: pd.DataFrame   # two-way clustered 95% CI on the log scale
    pvalues: pd.Series
    n_flights: int
    n_dates: int


# --- data ------------------------------------------------------------------------


def load_frame(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    frame = con.execute(
        """
        SELECT cabin_class, airline, route, dep_bucket, stops_group, travel_weekday,
               days_left, days_left_bucket, flight_code, is_price_outlier,
               price_inr, log_price
        FROM q8_model_frame
        """
    ).df()
    return frame


def most_common_levels(frame: pd.DataFrame) -> dict[str, str]:
    """Baseline rule (decision 4): the most common level of each factor."""
    return {col: frame[col].value_counts().idxmax() for col in FACTORS}


def subset(frame: pd.DataFrame, spec: Spec) -> pd.DataFrame:
    part = frame if spec.cabin_class is None else frame[frame.cabin_class == spec.cabin_class]
    return part.reset_index(drop=True)


# --- fitting ---------------------------------------------------------------------


def fit(spec: Spec, frame: pd.DataFrame, baselines: dict[str, str]) -> Fitted:
    data = subset(frame, spec)
    ols = smf.ols(spec.formula(baselines), data).fit()
    names = ols.params.index

    flights = data.flight_code.astype("category").cat.codes.to_numpy()
    dates = data.days_left.to_numpy()  # one travel date per days_left value

    def cluster_var(groups) -> np.ndarray:
        return np.diag(ols.get_robustcov_results(cov_type="cluster", groups=groups).cov_params())

    # Decision 3: two-way clustered, floored at the larger one-way variance.
    variance = np.maximum.reduce([
        cluster_var(np.column_stack([flights, dates])),
        cluster_var(flights),
        cluster_var(dates),
    ])
    se = pd.Series(np.sqrt(variance), index=names)
    n_dates = int(len(np.unique(dates)))
    t_crit = stats.t.ppf(0.975, n_dates - 1)
    hc3 = ols.get_robustcov_results(cov_type="HC3")

    return Fitted(
        spec=spec,
        data=data,
        ols=ols,
        params=ols.params,
        se=se,
        se_hc3=pd.Series(hc3.bse, index=names),
        ci=pd.DataFrame({"low": ols.params - t_crit * se, "high": ols.params + t_crit * se}),
        pvalues=pd.Series(2 * stats.t.sf(np.abs(ols.params / se), n_dates - 1), index=names),
        n_flights=int(len(np.unique(flights))),
        n_dates=n_dates,
    )


def pct(coef):
    return 100 * (np.exp(coef) - 1)


def effects_table(f: Fitted, baselines: dict[str, str],
                  spec_range: dict[str, tuple[float, float]] | None = None) -> pd.DataFrame:
    median_fare = float(f.data.price_inr.median())
    rows = []
    for col in f.spec.report or f.spec.factors:
        base = baselines[col]
        term = f"C({col}, Treatment(reference={base!r}))"
        counts = f.data[col].value_counts()
        order = LEVEL_ORDER.get(col, sorted(counts.index))
        for level in [lv for lv in order if lv in counts.index]:
            is_base = level == base
            name = f"{term}[T.{level}]"
            coef = 0.0 if is_base else float(f.params[name])
            low, high = (0.0, 0.0) if is_base else f.ci.loc[name]
            effect = pct(coef)
            lo_hi = spec_range.get(level) if spec_range else None
            rows.append({
                "model": f.spec.name,
                "cabin_class": f.spec.cabin_class or "Both",
                "factor": FACTORS[col],
                "level": level,
                "label": label(col, level),
                "baseline_level": base,
                "baseline_label": label(col, base),
                "is_baseline": is_base,
                "n": int(counts[level]),
                "is_sufficient": bool(counts[level] >= MIN_N),
                "coef": round(coef, 5),
                "se_clustered": None if is_base else round(float(f.se[name]), 5),
                "se_hc3": None if is_base else round(float(f.se_hc3[name]), 5),
                "pct_effect": round(effect, 2),
                "pct_ci_low": round(pct(low), 2),
                "pct_ci_high": round(pct(high), 2),
                "p_value": None if is_base else float(f.pvalues[name]),
                "ci_excludes_zero": (not is_base) and (low > 0 or high < 0),
                "median_fare": median_fare,
                "rupees_at_median": round(median_fare * effect / 100),
                "spec_min_pct": None if lo_hi is None else round(lo_hi[0], 2),
                "spec_max_pct": None if lo_hi is None else round(lo_hi[1], 2),
            })
    return pd.DataFrame(rows)


def holdout_r2(f: Fitted, baselines: dict[str, str]) -> float:
    """R² on a random 20% of fares the model never saw (fit on the other 80%)."""
    rng = np.random.default_rng(SEED)
    train = rng.random(len(f.data)) < 0.8
    model = smf.ols(f.spec.formula(baselines), f.data[train]).fit()
    test = f.data[~train]
    pred = model.predict(test)
    sse = ((test.log_price - pred) ** 2).sum()
    sst = ((test.log_price - test.log_price.mean()) ** 2).sum()
    return float(1 - sse / sst)


def fit_stats(f: Fitted, baselines: dict[str, str]) -> dict:
    resid = f.ols.resid
    _, _, skew, kurtosis = jarque_bera(resid)
    bp_lm, bp_p, _, _ = het_breuschpagan(resid, f.ols.model.exog)
    pred_fare = np.exp(f.ols.fittedvalues)
    days = f.data.days_left
    non_const = [n for n in f.params.index if n != "Intercept"]
    return {
        "model": f.spec.name,
        "cabin_class": f.spec.cabin_class or "Both",
        "formula": f.spec.formula(baselines),
        "n": int(f.ols.nobs),
        "n_params": int(len(f.params)),
        "r2": round(f.ols.rsquared, 4),
        "adj_r2": round(f.ols.rsquared_adj, 4),
        "holdout_r2": round(holdout_r2(f, baselines), 4),
        "rmse_log": round(float(np.sqrt(f.ols.mse_resid)), 4),
        "median_abs_pct_error": round(float(np.median(np.abs(pred_fare - f.data.price_inr) / f.data.price_inr) * 100), 1),
        "resid_skew": round(float(skew), 2),
        "resid_kurtosis": round(float(kurtosis), 2),
        "resid_sd_days_1_3": round(float(resid[days <= 3].std()), 4),
        "resid_sd_days_31_49": round(float(resid[days >= 31].std()), 4),
        "breusch_pagan_lm": round(float(bp_lm), 1),
        "breusch_pagan_p": float(bp_p),
        "condition_number": round(float(f.ols.condition_number), 1),
        "n_flight_clusters": f.n_flights,
        "n_date_clusters": f.n_dates,
        "median_se_ratio_clustered_vs_hc3": round(float((f.se[non_const] / f.se_hc3[non_const]).median()), 1),
    }


# --- robustness checks ------------------------------------------------------------


def weekday_spec_range(spec: Spec, frame: pd.DataFrame, baselines: dict[str, str]) -> dict[str, tuple[float, float]]:
    """Min and max weekday effect across spline flexibilities (point estimates)."""
    data = subset(frame, spec)
    base = baselines["travel_weekday"]
    term = f"C(travel_weekday, Treatment(reference={base!r}))"
    seen: dict[str, list[float]] = {base: [0.0]}
    for df_ in SPLINE_DF_CHECKS:
        params = smf.ols(spec.formula(baselines, spline_df=df_), data).fit().params
        for name, coef in params.items():
            if name.startswith(term):
                seen.setdefault(name.split("[T.")[1][:-1], []).append(float(pct(coef)))
    return {level: (min(v), max(v)) for level, v in seen.items()}


def smooth_last_minute_effect(f: Fitted) -> float:
    """Days 1-3 vs 31-49 from the spline curve of a weekday model (weekday held)."""
    grid = f.data.iloc[[0] * 49].copy()
    grid["days_left"] = np.arange(1, 50)
    curve = np.asarray(f.ols.predict(grid))
    return float(pct(curve[:3].mean() - curve[30:].mean()))


def robustness(fits: dict[str, Fitted], frame: pd.DataFrame, effects: pd.DataFrame,
               baselines: dict[str, str]) -> pd.DataFrame:
    rows = []
    for cls in ["economy", "business"]:
        main = effects[(effects.model == cls)]
        last_minute = float(main[(main.factor == "days_left") & (main.level == "01-03")].pct_effect.iloc[0])

        rows.append({
            "model": cls,
            "check": "Last-minute effect with a smooth days-left curve and weekday held constant",
            "main_value": last_minute,
            "alt_value": round(smooth_last_minute_effect(fits[f"{cls}_weekday"]), 2),
            "unit": "% (days 1-3 vs 31-49)",
            "note": "Days 1-3 are Fri-Sun, so part of the bucket effect is a weekend effect.",
        })

        spec = fits[cls].spec
        kept = subset(frame, spec)
        kept = kept[~kept.is_price_outlier]
        params = smf.ols(spec.formula(baselines), kept).fit().params
        alt = {name: float(pct(coef)) for name, coef in params.items()}
        term = f"C(days_left_bucket, Treatment(reference={baselines['days_left_bucket']!r}))"
        rows.append({
            "model": cls,
            "check": "Last-minute effect after dropping IQR price outliers",
            "main_value": last_minute,
            "alt_value": round(alt[f"{term}[T.01-03]"], 2),
            "unit": "% (days 1-3 vs 31-49)",
            "note": "The IQR rule flags most last-minute fares, so dropping them removes the effect itself.",
        })

        others = main[~main.is_baseline & main.factor.isin(["airline", "departure_time", "stops"])]
        changes = []
        for r in others.itertuples():
            col = next(c for c, f_ in FACTORS.items() if f_ == r.factor)
            name = f"C({col}, Treatment(reference={baselines[col]!r}))[T.{r.level}]"
            changes.append((abs(alt[name] - r.pct_effect), r.label))
        worst = max(changes)
        rows.append({
            "model": cls,
            "check": "Largest change in an airline / time / stops effect after dropping outliers",
            "main_value": 0.0,
            "alt_value": round(worst[0], 2),
            "unit": "percentage points",
            "note": f"Largest mover: {worst[1]}.",
        })
    return pd.DataFrame(rows)


# --- run ---------------------------------------------------------------------------


@dataclass
class Results:
    baselines: dict[str, str]
    effects: pd.DataFrame
    fit: pd.DataFrame
    robustness: pd.DataFrame
    fits: dict[str, Fitted]
    charts: list[Path] = field(default_factory=list)


def run(save: bool = True) -> Results:
    start = time.perf_counter()
    con = duckdb.connect(str(DB_PATH), read_only=not save)
    try:
        if save:
            con.execute(SQL_FILE.read_text())
        frame = load_frame(con)
        baselines = most_common_levels(frame)

        fits = {spec.name: fit(spec, frame, baselines) for spec in SPECS}
        effects = pd.concat(
            [
                effects_table(
                    f, baselines,
                    weekday_spec_range(f.spec, frame, baselines) if f.spec.spline_df else None,
                )
                for f in fits.values()
            ],
            ignore_index=True,
        )
        fit_table = pd.DataFrame([fit_stats(f, baselines) for f in fits.values()])
        checks = robustness(fits, frame, effects, baselines)
        results = Results(baselines, effects, fit_table, checks, fits)

        if save:
            import charts  # local module in src/

            q5 = con.execute(
                "SELECT cabin_class, travel_weekday, median_vs_week_avg_pct FROM q5_day_of_week_summary"
            ).df()
            for name, table in [("q8_model_effects", effects), ("q8_model_fit", fit_table),
                                ("q8_model_robustness", checks)]:
                con.register("tmp_table", table)
                con.execute(f"CREATE OR REPLACE TABLE {name} AS SELECT * FROM tmp_table")
                con.unregister("tmp_table")
                table.to_csv(EXPORT_DIR / f"{name}.csv", index=False)
            results.charts = [
                charts.model_effects(effects),
                charts.model_weekday(effects, q5),
                charts.model_diagnostics(fits, fit_table),
            ]
    finally:
        con.close()
    print_summary(results, time.perf_counter() - start)
    return results


def print_summary(r: Results, seconds: float) -> None:
    print(f"Fitted {len(r.fits)} models in {seconds:.0f}s. Baselines: "
          + ", ".join(f"{FACTORS[c]}={v}" for c, v in r.baselines.items()))
    print(r.fit[["model", "n", "n_params", "r2", "holdout_r2", "rmse_log",
                 "median_se_ratio_clustered_vs_hc3"]].to_string(index=False))
    key = r.effects[(r.effects.factor != "route") & ~r.effects.is_baseline]
    print(key[["model", "label", "pct_effect", "pct_ci_low", "pct_ci_high",
               "rupees_at_median"]].to_string(index=False))
    print(r.robustness[["model", "check", "main_value", "alt_value"]].to_string(index=False))
    for path in r.charts:
        print(f"  {path.relative_to(ANALYSIS_DIR)}")


if __name__ == "__main__":
    if len(sys.argv) > 1:
        sys.exit("usage: model.py")
    run(save=True)
