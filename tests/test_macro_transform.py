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


def test_yoy_quarterly_lag_4():
    df = pd.DataFrame({
        "date": pd.date_range("2020-01-01", periods=6, freq="QS"),
        "value": [100.0, 102.0, 104.0, 106.0, 110.0, 112.0],
        "source": ["fred"] * 6,
    })
    out = apply_transform(df, "yoy", frequency="quarterly")
    assert len(out) == 2
    assert abs(float(out.iloc[0]["value"]) - 10.0) < 1e-9
    assert abs(float(out.iloc[1]["value"]) - (112.0 / 102.0 - 1.0) * 100.0) < 1e-9


def test_yoy_monthly_still_lag_12():
    df = _idx(14)
    yoy = apply_transform(df, "yoy", frequency="monthly")
    assert len(yoy) == 2
    assert abs(float(yoy.iloc[0]["value"]) - 12.0) < 1e-9


def test_level_thousands():
    df = pd.DataFrame({
        "date": pd.to_datetime(["2026-01-01", "2026-01-08"]),
        "value": [209000.0, 210000.0],
        "source": ["fred", "fred"],
    })
    out = apply_transform(df, "level_thousands")
    assert list(out["value"]) == [209.0, 210.0]


def test_level_trillions():
    df = pd.DataFrame({
        "date": pd.to_datetime(["2026-01-01", "2026-04-01"]),
        "value": [39_065_421.0, 38_514_009.0],
        "source": ["fred", "fred"],
    })
    out = apply_transform(df, "level_trillions")
    assert abs(float(out.iloc[0]["value"]) - 39.065421) < 1e-9
    assert abs(float(out.iloc[1]["value"]) - 38.514009) < 1e-9
