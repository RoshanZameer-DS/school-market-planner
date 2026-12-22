"""Silver -> app_data/ (what the public app reads). No school names, contacts or raw source files leave this step.

Schools appear only as anonymous IDs with their community, curriculum, rating, size and location.
"""
import json
from pathlib import Path
import numpy as np
import pandas as pd
import duckdb

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "silver.duckdb"
OUT = ROOT / "app_data"


def growth_sources(e):
    """Year-on-year change split into continuing schools, new entrants and exits (a gap in a school's reporting reads as an exit/entry)."""
    p = e.pivot(index="school_id", columns="year", values="enrolment")
    rows = []
    for y in range(int(p.columns.min()) + 1, int(p.columns.max()) + 1):
        a, b = p[y - 1], p[y]
        both = a.notna() & b.notna()
        rows.append({"year": y, "continuing": float((b[both] - a[both]).sum()),
                     "entrants": float(b[b.notna() & a.isna()].sum()), "exits": float(-a[a.notna() & b.isna()].sum())})
    return pd.DataFrame(rows)


def school_points(s, e, seed=11):
    d = e[e.year == 2024].merge(s, on="school_id").dropna(subset=["lat"])
    rng = np.random.default_rng(seed)
    d = d.iloc[rng.permutation(len(d))].reset_index(drop=True)  # shuffled so the ID order says nothing
    d["school"] = [f"School {i + 1:03d}" for i in range(len(d))]
    d["rating"] = d["latest_rating"].replace("", np.nan).fillna("Not rated")
    d["fee_band"] = (d["avg_fee_2024"] / 5000).round() * 5000
    return d[["school", "community", "curriculum", "rating", "enrolment", "fee_band", "lat", "lon"]]


def run(db=DB, out=OUT):
    out.mkdir(exist_ok=True)
    con = duckdb.connect(str(db), read_only=True)
    s = con.execute("select * from schools").df()
    e = con.execute("select * from enrolment").df()
    files = {
        "series.csv": con.execute("select * from community_year").df(),
        "forecast.csv": con.execute("select * from forecast").df(),
        "backtest_summary.csv": con.execute("select * from backtest_summary").df(),
        "community_scores.csv": con.execute("select * from community_scores").df(),
        "growth_sources.csv": growth_sources(e),
        "school_points.csv": school_points(s, e),
    }
    con.close()
    for name, df in files.items():
        df.to_csv(out / name, index=False)
    for name in ("forecast_report.json", "dq_report.json"):
        report = json.loads((ROOT / "data" / name).read_text(encoding="utf-8"))
        report.pop("unmatched_schools_sample", None)  # real school names stay private
        (out / name).write_text(json.dumps(report, indent=2), encoding="utf-8")
    return {k: len(v) for k, v in files.items()}


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
