# -*- coding: utf-8 -*-
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_risk_js_consumes_mstr_close_on_underlying_chart():
    risk = (ROOT / "web" / "js" / "risk.js").read_text(encoding="utf-8")
    assert "mstr_close" in risk
    assert 'name: "MSTR"' in risk or "name: 'MSTR'" in risk
    assert "mstrRight" in risk or "mstrYAxisIndex" in risk or "gridIndex: 0" in risk
    assert "renderCandles(" in risk and "uChart," in risk
    assert "mstrClose" in risk
    assert "seriesFetchGen" in risk
    assert 'm.kind !== "add"' in risk
    # Volume subplot must keep yAxisIndex 1; MSTR uses a separate price-grid axis.
    assert "yAxisIndex: 1" in risk
