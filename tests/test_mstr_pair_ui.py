# -*- coding: utf-8 -*-
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LANGS = ("zh-CN", "zh-TW", "en", "ja", "ko")


def test_mstr_pair_i18n_and_dom_hooks():
    for lang in LANGS:
        pack = json.loads((ROOT / "web" / "i18n" / f"{lang}.json").read_text(encoding="utf-8"))
        assert pack["returns"]["mstrPairTitle"]
        assert pack["returns"]["mstrPairIbit"] == "IBIT" or "IBIT" in pack["returns"]["mstrPairIbit"]
        assert pack["returns"]["mstrPairMstr"] == "MSTR" or "MSTR" in pack["returns"]["mstrPairMstr"]

    risk = (ROOT / "web" / "js" / "risk.js").read_text(encoding="utf-8")
    assert "mstrPairReturnSectionHtml" in risk or "mstr-pair-return" in risk
    assert "paintMstrPairReturn" in risk
    assert "afterChart: mstrPairReturnSectionHtml()" in risk

    strategy = (ROOT / "web" / "js" / "strategyReturn.js").read_text(encoding="utf-8")
    assert "afterChart" in strategy
    # Pair block sits between chart-return and return-tables.
    chart_i = strategy.index('id="chart-return"')
    after_i = strategy.index("${afterChart}")
    tables_i = strategy.index("return-tables")
    assert chart_i < after_i < tables_i

    pair_js = ROOT / "web" / "js" / "mstrPairReturn.js"
    assert pair_js.exists()
    body = pair_js.read_text(encoding="utf-8")
    assert "mstr-pair-return" in body
    assert "chart-mstr-pair" in body
    assert "IBIT" in body and "MSTR" in body
