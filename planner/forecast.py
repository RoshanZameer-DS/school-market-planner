"""Forecast served enrolment (students) per community, judged by a rolling-origin backtest.

What is forecast: students enrolled in schools that exist and report. That is served demand, not unmet demand,
and it includes growth from new schools opening. The score module separates organic growth from openings.

Models are fixed in advance (no tuning on the test data):
  naive   last value carried forward
  cagr5   last-5-year compound growth, clipped
  shrunk  half own growth, half city-wide growth (pulls noisy small communities toward the city)
  holt    damped-trend exponential smoothing
The champion is the model with the lowest mean MASE over horizons 1-3, and only if it beats naive by >= 5%.
"""
import json, warnings
from pathlib import Path
import numpy as np
import pandas as pd
import duckdb
from statsmodels.tsa.holtwinters import ExponentialSmoothing

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "silver.duckdb"
CITY = "ALL DUBAI"
H = 3
MODELS = ["naive", "cagr5", "shrunk", "holt"]
G_LO, G_HI = -0.10, 0.20  # growth clip: a 5-year window can contain a school opening or closing


def _g(y, n=5):
    if len(y) <= n:
        return 0.0
    return float(np.clip((y.iloc[-1] / y.iloc[-1 - n]) ** (1 / n) - 1, G_LO, G_HI))


def predict(y, h, city_g, model):
    """y: Series indexed by year, ending at the forecast origin. Returns the h-step-ahead point forecast."""
    last = float(y.iloc[-1])
    if model == "naive":
        return last
    if model == "cagr5":
        return last * (1 + _g(y)) ** h
    if model == "shrunk":
        return last * (1 + 0.5 * _g(y) + 0.5 * city_g) ** h
    if model == "holt":
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                fit = ExponentialSmoothing(y.values.astype(float), trend="add", damped_trend=True,
                                           initialization_method="estimated").fit()
            return max(float(fit.forecast(h)[-1]), 0.0)
        except Exception:
            return last
    raise ValueError(model)


def series_table(con):
    """Wide table year x community of total enrolment, plus the city total."""
    df = con.execute("""select s.community, e.year, sum(e.enrolment) as enrolment
                        from enrolment e join schools s using(school_id) group by 1, 2""").df()
    wide = df.pivot(index="year", columns="community", values="enrolment").sort_index()
    wide[CITY] = df.groupby("year")["enrolment"].sum()
    return wide


def eligible(wide, last_year, min_students=2000, span=10):
    """Communities with an unbroken recent record and enough students to forecast."""
    recent = wide.loc[last_year - span + 1:last_year]
    ok = [c for c in wide.columns if c != CITY and recent[c].notna().all() and wide.loc[last_year, c] >= min_students]
    return ok + [CITY]


def backtest(wide, comms, first_origin=2017, last_year=None):
    last_year = last_year or int(wide.index.max())
    rows = []
    for origin in range(first_origin, last_year):
        city = wide.loc[:origin, CITY].dropna()
        city_g = _g(city)
        for c in comms:
            y = wide.loc[:origin, c].dropna()
            if len(y) < 8 or y.index[-1] != origin or len(y) != origin - y.index[0] + 1:
                continue
            scale = float(np.mean(np.abs(np.diff(y.values)))) or 1.0
            for h in range(1, H + 1):
                t = origin + h
                if t > last_year or pd.isna(wide.loc[t, c]):
                    continue
                for m in MODELS:
                    f = predict(y, h, city_g, m)
                    rows.append((origin, c, h, m, f, float(wide.loc[t, c]), scale))
    bt = pd.DataFrame(rows, columns=["origin", "community", "h", "model", "forecast", "actual", "scale"])
    bt["ape"] = (bt["forecast"] - bt["actual"]).abs() / bt["actual"]
    bt["mase"] = (bt["forecast"] - bt["actual"]).abs() / bt["scale"]
    bt["log_ratio"] = np.log(bt["actual"] / bt["forecast"].clip(lower=1))
    return bt


def summarise(bt):
    s = bt.groupby(["model", "h"]).agg(median_ape=("ape", "median"), mean_ape=("ape", "mean"),
                                       mase=("mase", "mean"), n=("ape", "size")).reset_index()
    naive = s[s.model == "naive"].set_index("h")["mase"]
    s["skill_vs_naive"] = 1 - s["mase"] / s["h"].map(naive)
    return s


def pick_champion(summary):
    overall = summary.groupby("model")["mase"].mean()
    best = overall.drop("naive").idxmin()
    return best if overall[best] <= 0.95 * overall["naive"] else "naive"


def interval_quantiles(bt, model, origins=None, lo=0.10, hi=0.90):
    d = bt[bt.model == model]
    if origins is not None:
        d = d[d.origin.isin(origins)]
    return d.groupby("h")["log_ratio"].quantile([lo, hi]).unstack().rename(columns={lo: "q_lo", hi: "q_hi"})


def coverage(bt, model, calib_origins, test_origins):
    """Honest check: interval widths learned on early origins, coverage measured on later ones."""
    q = interval_quantiles(bt, model, calib_origins)
    d = bt[(bt.model == model) & bt.origin.isin(test_origins)].join(q, on="h")
    inside = (d["log_ratio"] >= d["q_lo"]) & (d["log_ratio"] <= d["q_hi"])
    return float(inside.mean()), int(len(d))


def make_forecast(wide, comms, champion, q, last_year):
    rows = []
    city_g = _g(wide.loc[:last_year, CITY].dropna())
    for c in comms:
        y = wide.loc[:last_year, c].dropna()
        for h in range(1, H + 1):
            for m in MODELS:
                rows.append((c, last_year + h, h, m, predict(y, h, city_g, m)))
    fc = pd.DataFrame(rows, columns=["community", "year", "h", "model", "point"])
    fc["lo"] = fc["point"] * np.exp(fc["h"].map(q["q_lo"]))
    fc["hi"] = fc["point"] * np.exp(fc["h"].map(q["q_hi"]))
    fc["champion"] = fc["model"] == champion
    return fc


def run(db=DB):
    con = duckdb.connect(str(db))
    wide = series_table(con)
    last = int(wide.index.max())
    comms = eligible(wide, last)
    bt = backtest(wide, comms, last_year=last)
    summary = summarise(bt)
    champ = pick_champion(summary)
    q = interval_quantiles(bt, champ)
    cov, n_cov = coverage(bt, champ, calib_origins=range(2017, 2021), test_origins=range(2021, last))
    fc = make_forecast(wide, comms, champ, q, last)
    long = wide[comms].reset_index().melt(id_vars="year", var_name="community", value_name="enrolment").dropna()
    for name, df in [("community_year", long), ("backtest", bt), ("backtest_summary", summary), ("forecast", fc)]:
        con.register("df_", df)
        con.execute(f"CREATE OR REPLACE TABLE {name} AS SELECT * FROM df_")
        con.unregister("df_")
    con.close()
    overall = summary.groupby("model")["mase"].mean().round(3).to_dict()
    report = {"last_year": last, "series": len(comms), "backtest_rows": len(bt), "mase_by_model": overall,
              "champion": champ, "interval_80_coverage_out_of_sample": round(cov, 3), "coverage_cases": n_cov,
              "city_forecast": fc[(fc.community == CITY) & fc.champion][["year", "point", "lo", "hi"]].round(0).to_dict("records")}
    (ROOT / "data" / "forecast_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
