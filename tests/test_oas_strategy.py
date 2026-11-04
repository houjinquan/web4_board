# -*- coding: utf-8 -*-
from __future__ import annotations

from pathlib import Path

import pandas as pd

from metrics.oas_strategy import build_oas_overlay


def _plant(root: Path) -> None:
    path = root / "data" / "oas_daily" / "parquet" / "QQQ.parquet"
    path.parent.mkdir(parents=True, exist_ok=True)
    n = 100
    dates = pd.bdate_range("2024-01-02", periods=n)
    price = [100.0] * n
    put_call = [1.0] * n
    price[-1] = 50.0
    put_call[-1] = 5.0
    pd.DataFrame({
        "date": dates,
        "price": price,
        "max_pain": [100.0] * n,
        "vwiv": [1.0] * n,
        "put_call": put_call,
        "skew_25d": [0.02] * n,
    }).to_parquet(path, index=False)


def test_overlay_marks_bottom_and_buys_next_open(tmp_path, monkeypatch):
    monkeypatch.setenv("WEB4_OPTION_ROOT", str(tmp_path))
    _plant(tmp_path)
    dates = [d.date().isoformat() for d in pd.bdate_range("2024-01-02", periods=100)]
    series = {
        "dates": dates,
        "ohlc": {
            "open": [100.0] * 100,
            "close": [100.0] * 100,
        },
    }
    overlay = build_oas_overlay("QQQ", series, option_root=tmp_path, range_code="ALL")
    assert overlay["gates"]["narrative"][-1] == "bottom"
    assert overlay["gates"]["gap_bottom"][-1] is True
    assert overlay["gates"]["skew_diag"][-1] == "veto_bottom"
    assert overlay["markers"]["p_option_oas_ol"] == []
    book = overlay["windows"]["p_option_oas_ol"]["ALL"]
    # Last-bar bottom cannot fill next open; still show a narrative-only row.
    assert [row["date"] for row in book["trades"]] == [dates[-1]]
    assert book["trades"][0]["narrative"] == "bottom"
    assert book["trades"][0]["side"] == ""
    assert book["metrics"]["n_trades"] == 0
    assert book["position"][-1] == 0.0
