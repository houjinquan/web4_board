import pandas as pd

from config import load_settings
from metrics.realized_vol import realized_vol_annualized


def test_realized_vol_constant_series_low():
    closes = pd.Series(100.0, index=pd.date_range("2026-01-01", periods=30))
    rv = realized_vol_annualized(closes, window=20)
    assert rv.iloc[-1] == 0.0
