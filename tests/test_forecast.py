import sys
from pathlib import Path
import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from planner import forecast as F


def _wide(seed=0):
    rng = np.random.default_rng(seed)
    years = range(2010, 2025)
    data = {c: 3000 * (1 + g) ** np.arange(15) * rng.normal(1, 0.02, 15) for c, g in [("A", .04), ("B", .07), ("C", .01)]}
    w = pd.DataFrame(data, index=years)
    w[F.CITY] = w.sum(axis=1)
    return w


def test_cagr5_is_exact_on_a_clean_exponential():
    y = pd.Series(100 * 1.05 ** np.arange(8), index=range(2010, 2018))
    assert F.predict(y, 2, 0.0, "cagr5") == pytest.approx(y.iloc[-1] * 1.05 ** 2)


def test_growth_is_clipped():
    y = pd.Series([100, 100, 100, 100, 100, 100, 1000], index=range(2011, 2018))
    assert F._g(y) == F.G_HI


def test_backtest_never_sees_the_future():
    w = _wide()
    comms = ["A", "B", "C", F.CITY]
    a = F.backtest(w, comms, last_year=2024)
    w2 = w.copy()
    w2.loc[2024] *= 3  # change only the final year
    b = F.backtest(w2, comms, last_year=2024)
    key = ["origin", "community", "h", "model"]
    m = a.merge(b, on=key, suffixes=("_a", "_b"))
    assert len(m) == len(a) > 0
    assert np.allclose(m["forecast_a"], m["forecast_b"])  # forecasts unchanged: they only use data up to the origin


def test_champion_must_beat_naive_by_five_percent():
    rows = [(m, h, 1.0 if m == "naive" else 0.97) for m in F.MODELS for h in (1, 2, 3)]
    s = pd.DataFrame(rows, columns=["model", "h", "mase"])
    assert F.pick_champion(s) == "naive"
    s.loc[s.model == "cagr5", "mase"] = 0.80
    assert F.pick_champion(s) == "cagr5"


def test_intervals_bracket_the_point():
    w = _wide()
    comms = ["A", "B", F.CITY]
    bt = F.backtest(w, comms, last_year=2024)
    q = F.interval_quantiles(bt, "shrunk")
    fc = F.make_forecast(w, comms, "shrunk", q, 2024)
    assert (fc["lo"] <= fc["point"]).all() and (fc["point"] <= fc["hi"]).all()
    assert set(fc["h"]) == {1, 2, 3}


@pytest.mark.skipif(not F.DB.exists(), reason="silver database not built")
def test_real_run_outputs_are_sane():
    r = F.run()
    assert r["series"] >= 30 and r["champion"] in F.MODELS
    assert 0.5 < r["interval_80_coverage_out_of_sample"] <= 1.0
    city = r["city_forecast"]
    assert all(c["lo"] < c["point"] < c["hi"] for c in city)
