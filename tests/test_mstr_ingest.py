# -*- coding: utf-8 -*-
from __future__ import annotations

import pandas as pd


def test_read_mstr_empty_and_roundtrip(tmp_path, monkeypatch):
    from ingest import mstr as mstr_mod

    empty = mstr_mod.read_mstr(tmp_path)
    assert list(empty.columns) == ["date", "open", "high", "low", "close"]
    assert empty.empty

    frame = pd.DataFrame(
        {
            "date": pd.to_datetime(["2024-01-02", "2024-01-03"]),
            "open": [100.0, 110.0],
            "high": [105.0, 115.0],
            "low": [99.0, 109.0],
            "close": [104.0, 112.0],
        }
    )
    monkeypatch.setattr(mstr_mod, "_fetch", lambda start: frame)
    mstr_mod.refresh_mstr_price(tmp_path)
    out = mstr_mod.read_mstr(tmp_path)
    assert len(out) == 2
    assert float(out["close"].iloc[-1]) == 112.0
