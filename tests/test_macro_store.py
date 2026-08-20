import pandas as pd
from storage.macro_store import read_macro_series, upsert_macro_series


def test_upsert_and_read_macro(tmp_path):
    df = pd.DataFrame({
        "date": pd.to_datetime(["2026-01-02", "2026-01-03"]),
        "value": [4.1, 4.2],
        "source": ["fred", "fred"],
    })
    upsert_macro_series("dgs10", df, tmp_path)
    out = read_macro_series("dgs10", tmp_path)
    assert len(out) == 2
    assert float(out.iloc[-1]["value"]) == 4.2
    upsert_macro_series("dgs10", pd.DataFrame({
        "date": pd.to_datetime(["2026-01-03"]),
        "value": [4.25],
        "source": ["treasury"],
    }), tmp_path)
    out2 = read_macro_series("dgs10", tmp_path)
    assert len(out2) == 2
    assert float(out2.iloc[-1]["value"]) == 4.25
    assert out2.iloc[-1]["source"] == "treasury"


def test_read_missing_empty(tmp_path):
    out = read_macro_series("missing", tmp_path)
    assert out.empty
