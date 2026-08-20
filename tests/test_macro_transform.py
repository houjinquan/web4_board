import pandas as pd
from metrics.macro_transform import apply_transform, spread_series


def _idx(n=14, start="2020-01-01", freq="MS"):
    return pd.DataFrame({
        "date": pd.date_range(start, periods=n, freq=freq),
        "value": [100 + i for i in range(n)],
        "source": ["t"] * n,
    })


def test_yoy_and_mom_and_diff():
    df = _idx(14)
    yoy = apply_transform(df, "yoy")
    assert len(yoy) == 2
    assert abs(float(yoy.iloc[0]["value"]) - 12.0) < 1e-9
    mom = apply_transform(df, "mom")
    assert abs(float(mom.iloc[0]["value"]) - 1.0) < 1e-9
    diff = apply_transform(df, "diff")
    assert float(diff.iloc[0]["value"]) == 1.0


def test_spread_inner_join():
    left = pd.DataFrame({"date": pd.to_datetime(["2026-01-02", "2026-01-03"]), "value": [4.0, 4.2]})
    right = pd.DataFrame({"date": pd.to_datetime(["2026-01-02", "2026-01-03"]), "value": [3.5, 3.6]})
    out = spread_series(left, right)
    assert abs(float(out.iloc[0]["value"]) - 0.5) < 1e-9
    assert abs(float(out.iloc[1]["value"]) - 0.6) < 1e-9
