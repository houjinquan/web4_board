# -*- coding: utf-8 -*-
"""IBIT/MSTR pair UI is removed; YINN/MSTR live on the us_equity board."""
from __future__ import annotations

import json
from pathlib import Path

from config import get_market, load_markets

ROOT = Path(__file__).resolve().parents[1]
LANGS = ("zh-CN", "zh-TW", "en", "ja", "ko")


def test_yinn_mstr_markets_and_pair_ui_removed():
    ids = [m.id for m in load_markets() if m.board == "us_equity"]
    assert ids[-4:] == ["us_yinn_vhscei", "us_upro_vix", "us_tqqq_vix", "us_mstr_bitvx"]
    yinn = get_market("us_yinn_vhscei")
    mstr = get_market("us_mstr_bitvx")
    assert yinn.underlying.symbol == "YINN"
    assert yinn.vol.provider == "market_ref"
    assert yinn.vol.symbol == "hk_hscei_vhscei"
    assert mstr.underlying.symbol == "MSTR"
    assert mstr.vol.provider == "market_ref"
    assert mstr.vol.symbol == "us_ibit_bitvx"

    for lang in LANGS:
        pack = json.loads((ROOT / "web" / "i18n" / f"{lang}.json").read_text(encoding="utf-8"))
        assert pack["markets"]["us_yinn_vhscei"] == "YINN / VHSCEI"
        assert pack["markets"]["us_mstr_bitvx"] == "MSTR / BITVX"
        assert pack["marketNames"]["us_yinn_vhscei"]["vol"] == "VHSCEI"
        assert pack["marketNames"]["us_mstr_bitvx"]["vol"] == "BITVX"

    risk = (ROOT / "web" / "js" / "risk.js").read_text(encoding="utf-8")
    assert "mstrPairReturnSectionHtml" not in risk
    assert "paintMstrPairReturn" not in risk
    assert "mstr-pair-return" not in risk
    assert not (ROOT / "web" / "js" / "mstrPairReturn.js").exists()

    home = (ROOT / "web" / "js" / "home.js").read_text(encoding="utf-8")
    assert "signedDeltaText" in home
    assert "pill-change-stack" not in home
    assert "signedDeltaStackHtml" not in home
    css = (ROOT / "web" / "styles.css").read_text(encoding="utf-8")
    assert "pill-change-stack" not in css
    assert "white-space: nowrap" in css
