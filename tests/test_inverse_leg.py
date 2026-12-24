# -*- coding: utf-8 -*-
"""Tests for inverse-leg pair execution (YINN/YANG, UPRO/SPXU, TQQQ/SQQQ)."""

from __future__ import annotations

import pandas as pd
import pytest

from config import get_market
from ingest.inverse_etf import INVERSE_LEG_PAIRS, inverse_etf_parquet_path
from metrics.strategy_windows import pack_market_one, pack_market_windows
from scripts.sync_to_aliyun import market_refresh_relpaths
from strategy.inverse_leg import attach_inverse_leg_books, simulate_inverse_leg
from strategy.p_v_link import SIGNAL_FOLLOW_LEADER, SPX_LEADER_ID


def test_new_inverse_leg_markets_config_and_signal_follow():
    for mid, sym in (("us_upro_vix", "UPRO"), ("us_tqqq_vix", "TQQQ")):
        m = get_market(mid)
        assert m.board == "us_equity"
        assert m.underlying.provider == "yahoo"
        assert m.underlying.symbol == sym
        assert m.vol.provider == "market_ref"
        assert m.vol.symbol == "us_spx_vix"
        assert SIGNAL_FOLLOW_LEADER[mid] == SPX_LEADER_ID
    assert set(INVERSE_LEG_PAIRS) == {"us_yinn_vhscei", "us_upro_vix", "us_tqqq_vix"}


def test_simulate_inverse_leg_long_then_switch_to_inverse():
    dates = ["2024-01-02", "2024-01-03", "2024-01-04", "2024-01-05"]
    # Signal day 0 -> long (fills day 1 open at 100)
    # Signal day 1 -> short (fills day 2 open: sell main at 110, buy inv at 20)
    # Day 2 close: inv goes 20 -> 22 (+10%)
    # Signal day 2 -> flat (fills day 3 open: sell inv at 24 -> +20% from 20)
    sim = simulate_inverse_leg(
        dates=dates,
        main_opens=[99.0, 100.0, 110.0, 105.0],
        main_closes=[100.0, 105.0, 108.0, 104.0],
        inv_dates=dates,
        inv_opens=[21.0, 20.5, 20.0, 24.0],
        inv_closes=[20.5, 20.0, 22.0, 24.5],
        positions=["long", "short", "flat", "flat"],
        warmup=[False, False, False, False],
        narratives=["bottom", "top", "short_slaughter", "none"],
        main_symbol="YINN",
        inverse_symbol="YANG",
        fee_bps=5.0,
    )
    fee = 5.0 / 10_000.0
    assert sim["sleeve"] == ["cash", "main", "inverse", "cash"]
    # Day 1: buy main at 100, close at 105
    expected_d1 = (1.0 - fee) * (105.0 / 100.0)
    assert sim["equity"][1] == pytest.approx(expected_d1)
    # Day 2: main 105->110, sell main (-fee), buy inv at 20 (-fee), inv 20->22
    expected_d2 = expected_d1 * (110.0 / 105.0) * (1.0 - fee) * (1.0 - fee) * (22.0 / 20.0)
    assert sim["equity"][2] == pytest.approx(expected_d2)
    # Day 3: inv 22->24, sell inv (-fee)
    expected_d3 = expected_d2 * (24.0 / 22.0) * (1.0 - fee)
    assert sim["equity"][3] == pytest.approx(expected_d3)

    buys = [t for t in sim["trades"] if t["side"] == "buy"]
    assert [t["position"] for t in buys] == ["YINN", "YANG"]
    assert len(sim["trade_returns"]) == 2


def test_simulate_inverse_leg_stays_cash_during_warmup_or_missing_inverse():
    dates = ["2024-01-02", "2024-01-03", "2024-01-04"]
    sim = simulate_inverse_leg(
        dates=dates,
        main_opens=[100.0, 100.0, 100.0],
        main_closes=[100.0, 100.0, 100.0],
        inv_dates=["2024-01-04"],
        inv_opens=[50.0],
        inv_closes=[55.0],
        positions=["short", "short", "short"],
        warmup=[True, False, False],
        narratives=["top", "top", "top"],
        main_symbol="UPRO",
        inverse_symbol="SPXU",
        fee_bps=5.0,
    )
    # Day 0 warmup -> cash; Day 1 signal short -> Day 2 open buys SPXU
    assert sim["sleeve"] == ["cash", "cash", "inverse"]
    assert sim["equity"][0] == 1.0
    assert sim["equity"][1] == 1.0
    assert sim["equity"][2] > 1.05


def test_pack_market_windows_uses_inverse_equity_and_main_buy_hold(tmp_path):
    dates = ["2024-01-02", "2024-01-03", "2024-01-04"]
    inv_df = pd.DataFrame(
        {
            "date": pd.to_datetime(dates),
            "open": [10.0, 10.0, 12.0],
            "high": [10.0, 12.0, 13.0],
            "low": [10.0, 10.0, 12.0],
            "close": [10.0, 12.0, 12.0],
        }
    )
    inv_path = inverse_etf_parquet_path("YANG", tmp_path)
    inv_path.parent.mkdir(parents=True, exist_ok=True)
    inv_df.to_parquet(inv_path, index=False)

    bars = pd.DataFrame(
        {
            "date": pd.to_datetime(dates),
            "underlying_open": [100.0, 90.0, 80.0],
            "underlying_high": [100.0, 90.0, 80.0],
            "underlying_low": [90.0, 80.0, 80.0],
            "underlying_close": [100.0, 90.0, 80.0],
            "vol_close": [20.0, 25.0, 30.0],
        }
    )
    pv = {
        "dates": dates,
        "warmup": [False, False, False],
        "daily": {"narrative": ["top", "none", "none"]},
        "ls": {"positions": ["short", "short", "short"], "markers": [], "holds": []},
        "short": {"positions": ["short", "short", "short"], "markers": [], "holds": []},
        "long": {"positions": ["flat", "flat", "flat"], "markers": [], "holds": []},
    }
    attach_inverse_leg_books(pv, bars, "us_yinn_vhscei", tmp_path)
    series = {
        "dates": dates,
        "underlying_ohlc": {
            "open": [100.0, 90.0, 80.0],
            "high": [100.0, 90.0, 80.0],
            "low": [90.0, 80.0, 80.0],
            "close": [100.0, 90.0, 80.0],
        },
        "range_windows": {"ALL": [0, 2]},
        "p_v_link": pv,
    }
    packed = pack_market_windows(series, "ALL")
    ls = packed["p_v_link_ls"]["ALL"]
    os_book = packed["p_v_link_os"]["ALL"]
    assert ls["curve"][-1] > 0.15  # YANG went 10 -> 12 (+20% minus 5bp)
    assert os_book["curve"][-1] == pytest.approx(ls["curve"][-1])
    # Buy & Hold stays main ETF (YINN: 100 -> 80 = -20%)
    assert ls["buy_hold_curve"][-1] == pytest.approx(-0.2)
    assert ls["position"] == [0.0, -1.0, -1.0]
    one = pack_market_one(series, "p_v_link_ls", "ALL")
    assert one is not None
    assert one["ALL"]["curve"] == ls["curve"]


def test_sync_relpaths_include_inverse_etf_parquet():
    assert "parquet/yang.parquet" in market_refresh_relpaths("us_yinn_vhscei")
    assert "parquet/spxu.parquet" in market_refresh_relpaths("us_upro_vix")
    assert "parquet/sqqq.parquet" in market_refresh_relpaths("us_tqqq_vix")
    assert "parquet/yang.parquet" not in market_refresh_relpaths("us_aapl_vxapl")
