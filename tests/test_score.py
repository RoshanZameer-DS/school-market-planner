import sys
from pathlib import Path
import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from planner import score as S, export as X


def _m(n=12, seed=0):
    r = np.random.default_rng(seed)
    return pd.DataFrame({"community": [f"C{i}" for i in range(n)], "forecast_growth": r.normal(.08, .03, n),
                         "organic_growth": r.normal(.04, .02, n), "median_fee": r.normal(40000, 15000, n),
                         "quality_gap": r.uniform(0, 1, n), "premium_competitors": r.integers(0, 6, n)})


def test_unknown_values_are_neutral_not_punished():
    s = pd.Series([1.0, 2.0, np.nan, 3.0])
    assert S.pct(s)[2] == 0.5


def test_more_competitors_scores_lower():
    s = pd.Series([0, 3, 6])
    p = S.pct(s, higher_is_better=False)
    assert p.iloc[0] > p.iloc[1] > p.iloc[2]


def test_weights_are_normalised_and_scores_bounded():
    m = _m()
    a = S.score(m, {k: 1 for k in S.WEIGHTS})
    b = S.score(m, {k: 10 for k in S.WEIGHTS})
    assert (a["score"] == b["score"]).all() and a["score"].between(0, 1).all()


def test_stability_is_a_share_and_sums_to_top_n():
    st = S.stability(_m(), draws=200, top=5)
    assert st.between(0, 1).all() and st.sum() == pytest.approx(5, abs=0.01)


def test_growth_sources_adds_up():
    e = pd.DataFrame({"school_id": [1, 1, 2, 3, 3], "year": [2010, 2011, 2011, 2010, 2011], "enrolment": [100, 110, 50, 80, 80]})
    g = X.growth_sources(e).iloc[0]
    total = e[e.year == 2011].enrolment.sum() - e[e.year == 2010].enrolment.sum()
    assert g.continuing + g.entrants + g.exits == total


@pytest.mark.skipif(not X.DB.exists(), reason="silver database not built")
def test_public_points_hold_no_school_names(tmp_path):
    import duckdb
    con = duckdb.connect(str(X.DB), read_only=True)
    s = con.execute("select * from schools").df(); e = con.execute("select * from enrolment").df()
    pts = X.school_points(s, e)
    names = set(s["school"].str.lower())
    assert not any(str(v).lower() in names for col in pts.columns for v in pts[col].astype(str).unique())
    assert pts["school"].str.match(r"School \d{3}$").all()
