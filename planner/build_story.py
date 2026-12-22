"""Builds story/index.html from story/template.html and the public app_data files. Every number on the page comes from here."""
import json, os
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
A = ROOT / "app_data"
CITY = "ALL DUBAI"


def payload():
    series = pd.read_csv(A / "series.csv")
    fc = pd.read_csv(A / "forecast.csv")
    sc = pd.read_csv(A / "community_scores.csv").sort_values("rank")
    bs = pd.read_csv(A / "backtest_summary.csv")
    pts = pd.read_csv(A / "school_points.csv")
    rep = json.loads((A / "forecast_report.json").read_text())
    champ = rep["champion"]
    cf = fc[fc.champion]

    def one(name):
        s = series[series.community == name].sort_values("year")
        f = cf[cf.community == name].sort_values("year")
        return {"series": [[int(y), int(v)] for y, v in zip(s.year, s.enrolment)],
                "fc": [[int(r.year), round(r.point), round(r.lo), round(r.hi)] for r in f.itertuples()]}

    comms = []
    for r in sc.itertuples():
        d = one(r.community)
        d.update({"name": r.community.title(), "students": int(r.students_2024), "schools": int(r.schools),
                  "growth": round(r.forecast_growth, 6), "organic": None if pd.isna(r.organic_growth) else round(r.organic_growth, 6),
                  "newShare": round(r.new_school_share, 3), "fee": None if pd.isna(r.median_fee) else round(r.median_fee, 2),
                  "gap": None if pd.isna(r.quality_gap) else round(r.quality_gap, 6), "rivals": int(r.premium_competitors),
                  "top5": round(r.top5_share, 3), "rank": int(r.rank)})
        comms.append(d)
    return {
        **{"city": one(CITY)},
        "growth": pd.read_csv(A / "growth_sources.csv").round(0).to_dict("records"),
        "comms": comms,
        "schools": [{"id": r.school.split()[-1], "c": r.community.title(), "cur": r.curriculum, "r": r.rating, "e": int(r.enrolment),
                     "la": round(r.lat, 4), "lo": round(r.lon, 4)} for r in pts.itertuples()],
        "bt": [{"m": r.model, "h": int(r.h), "mase": round(r.mase, 2), "skill": round(r.skill_vs_naive, 3)} for r in bs.itertuples()],
        "rep": {"coverage": rep["interval_80_coverage_out_of_sample"], "cases": rep["coverage_cases"], "rows": rep["backtest_rows"],
                "champion": champ, "skill3": float(bs[(bs.model == champ) & (bs.h == 3)].skill_vs_naive.iloc[0])},
    }


def build():
    html = (ROOT / "story" / "template.html").read_text(encoding="utf-8").replace("__DATA__", json.dumps(payload(), separators=(",", ":")))
    out = ROOT / "story" / "index.html"
    out.write_text(html, encoding="utf-8")
    return out, len(html)


if __name__ == "__main__":
    print(build())
