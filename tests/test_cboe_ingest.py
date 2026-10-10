import pandas as pd

from ingest.cboe import cboe_symbol, parse_cboe_history


SAMPLE = """DATE,OPEN,HIGH,LOW,CLOSE
6/1/2010,44.00,46.00,43.00,44.97
10/7/2026,28.10,28.80,27.50,28.12
10/8/2026,28.39,28.63,27.40,27.90
"""


def test_cboe_symbol_strips_yahoo_caret():
    assert cboe_symbol("^VXAPL") == "VXAPL"
    assert cboe_symbol("vxazn") == "VXAZN"


def test_parse_cboe_history_filters_start_and_keeps_ohlc():
    out = parse_cboe_history(SAMPLE, "2026-10-08")
    assert list(out.index.strftime("%Y-%m-%d")) == ["2026-10-08"]
    row = out.iloc[-1]
    assert row["open"] == 28.39
    assert row["high"] == 28.63
    assert row["low"] == 27.40
    assert row["close"] == 27.90


def test_parse_cboe_history_full_window_keeps_older_rows():
    out = parse_cboe_history(SAMPLE, "2006-10-09")
    assert len(out) == 3
    assert out.index.min() == pd.Timestamp("2010-06-01")


CLOSE_ONLY = """DATE,VIXEQ
06/19/2014,20.78
10/08/2026,39.75
"""


def test_parse_cboe_history_accepts_close_only_symbol_column():
    out = parse_cboe_history(CLOSE_ONLY, "2014-01-01")
    assert list(out.index.strftime("%Y-%m-%d")) == ["2014-06-19", "2026-10-08"]
    assert out.iloc[-1]["close"] == 39.75
    assert "open" not in out.columns
