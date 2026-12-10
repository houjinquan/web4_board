# -*- coding: utf-8 -*-
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_risk_js_consumes_mstr_close_on_underlying_chart():
    risk = (ROOT / "web" / "js" / "risk.js").read_text(encoding="utf-8")
    detail = (ROOT / "web" / "js" / "detailBoard.js").read_text(encoding="utf-8")
    assert "renderCandles(" in risk and "uChart," in risk
    assert "seriesFetchGen" in risk
    assert "paintDetailCandles" in detail
    # Volume subplot must keep yAxisIndex 1 on the shared detail pane.
    assert "yAxisIndex: 1" in detail
