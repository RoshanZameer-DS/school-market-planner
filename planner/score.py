"""Community attractiveness score: a transparent screening heuristic, not a validated predictor.

Five percentile-rank components, weighted (weights are inputs, not secrets):
  demand   forecast growth, 2024 to 2027 (champion model from forecast.py)
  organic  growth of schools that existed in both 2019 and 2024 (demand not caused by new openings)
  price    median average fee (headroom for a premium offer)
  gap      share of students NOT in Outstanding / Very good schools (room for a quality entrant)
  room     fewer premium competitors is better
The stability check redraws the weights 1,000 times and reports how often each community stays in the top 5.
"""
import json
from pathlib import Path
import numpy as np
import pandas as pd
import duckdb

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "silver.duckdb"
WEIGHTS = {"demand": 0.30, "organic": 0.20, "price": 0.20, "gap": 0.15, "room": 0.15}
TOP = ("Outstanding", "Very good")
BASE, NOW, HORIZON = 2019, 2024, 3


def pct(s, higher_is_better=True):
    r = s.rank(pct=True)
    r = r if higher_is_better else 1 - r + 1 / len(s)
    return r.fillna(0.5)  # unknown = neutral, never rewarded or punished


def metrics(con):
    s = con.execute("select * from schools").df()
    e = con.execute("select * from enrolment").df()
    fc = con.execute("select * from forecast where champion and community <> 'ALL DUBAI'").df()
    comms = fc["community"].unique()
    now = e[e.year == NOW].merge(s[["school_id", "community", "latest_rating", "avg_fee_2024"]], on="school_id")
    base = e[e.year == BASE][["school_id", "enrolment"]].rename(columns={"enrolment": "base"})
    now = now.merge(base, on="school_id", how="left")
    fee_p75 = s["avg_fee_2024"].quantile(0.75)
    rows = []
    for c in comms:
        d = now[now.community == c]
        same = d.dropna(subset=["base"])
        org = (same["enrolment"].sum() / same["base"].sum()) ** (1 / (NOW - BASE)) - 1 if len(same) >= 3 else np.nan
        rated = d[d.latest_rating.notna() & (d.latest_rating != "")]
        top_share = rated.loc[rated.latest_rating.isin(TOP), "enrolment"].sum() / rated["enrolment"].sum() if len(rated) else np.nan
        f = fc[(fc.community == c) & (fc.year == NOW + HORIZON)]["point"].iloc[0]
        rows.append({
            "community": c, "students_2024": int(d["enrolment"].sum()), "schools": int(len(d)),
            "forecast_2027": round(float(f)), "forecast_growth": (f / d["enrolment"].sum()) ** (1 / HORIZON) - 1,
            "organic_growth": org, "new_school_share": 1 - same["enrolment"].sum() / d["enrolment"].sum(),
            "median_fee": d["avg_fee_2024"].median(), "top_rated_share": top_share,
            "quality_gap": 1 - top_share if pd.notna(top_share) else np.nan,
            "premium_competitors": int((d["avg_fee_2024"] >= fee_p75).sum()),
        })
    return pd.DataFrame(rows)


def components(m):
    return pd.DataFrame({"community": m["community"], "demand": pct(m["forecast_growth"]),
                         "organic": pct(m["organic_growth"]), "price": pct(m["median_fee"]),
                         "gap": pct(m["quality_gap"]), "room": pct(m["premium_competitors"], False)})


def score(m, weights=WEIGHTS):
    c = components(m)
    w = pd.Series(weights) / sum(weights.values())
    out = m.copy()
    out["score"] = (c[list(w.index)] * w).sum(axis=1).round(3).values
    out["rank"] = out["score"].rank(ascending=False, method="min").astype(int)
    return out.sort_values("rank")


def stability(m, draws=1000, top=5, seed=7):
    """Share of random weightings in which each community lands in the top `top`."""
    c = components(m).set_index("community")
    rng = np.random.default_rng(seed)
    hits = pd.Series(0.0, index=c.index)
    for w in rng.dirichlet(np.ones(len(WEIGHTS)), draws):
        sc = (c[list(WEIGHTS)] * w).sum(axis=1)
        hits[sc.nlargest(top).index] += 1
    return (hits / draws).round(3)


def run(db=DB):
    con = duckdb.connect(str(db))
    m = metrics(con)
    sc = score(m)
    st = stability(m)
    sc["top5_share"] = sc["community"].map(st)
    con.register("df_", sc)
    con.execute("CREATE OR REPLACE TABLE community_scores AS SELECT * FROM df_")
    con.close()
    return sc


if __name__ == "__main__":
    pd.set_option("display.width", 200)
    r = run()
    print(r[["rank", "community", "students_2024", "forecast_growth", "organic_growth", "median_fee", "quality_gap", "score", "top5_share"]].head(10).round(3).to_string(index=False))
