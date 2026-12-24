# -*- coding: utf-8 -*-
"""标普信号跟随：前一美国收盘，下一根当地开盘才成交。"""

from types import SimpleNamespace

import pandas as pd

from backtest.engine import simulate_positions
from strategy import spx_follow
from strategy.p_v_link import SIGNAL_FOLLOW_LEADER, SPX_FOLLOWER_IDS, follow_leader_signal
from strategy.spx_follow import (
    compute_market_p_v_link,
    invalidate_leader_cache_for,
    order_markets_for_signal_follow,
)


def _pack(dates, narratives, positions, price_state):
    n = len(dates)
    ops = ["open" if pos == "long" else "none" for pos in positions]
    return {
        "dates": list(dates),
        "cells": ["none"] * n,
        "daily": {
            "narrative": list(narratives),
            "short_op": ["none"] * n,
            "long_op": ops,
            "cell": ["none"] * n,
            "price_state": list(price_state),
        },
        "long": {"positions": list(positions), "markers": [], "holds": []},
        "short": {"positions": ["flat"] * n, "markers": [], "holds": []},
        "ls": {"positions": list(positions), "markers": [], "holds": []},
    }


def _bars(dates: list[str]) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "date": pd.to_datetime(dates),
            "underlying_close": [100.0 + i for i in range(len(dates))],
            "vol_close": [20.0 + i for i in range(len(dates))],
            "source": ["test"] * len(dates),
        }
    )


def test_followers_are_the_five_agreed_markets():
    assert SPX_FOLLOWER_IDS == {
        "us_dji_vxd",
        "us_ndx_vxn",
        "us_rut_rvx",
        "us_efa_vxefa",
        "jp_n225_jniv",
        "us_upro_vix",
        "us_tqqq_vix",
    }
    assert SIGNAL_FOLLOW_LEADER["us_yinn_vhscei"] == "hk_hscei_vhscei"
    assert SIGNAL_FOLLOW_LEADER["us_mstr_bitvx"] == "us_ibit_bitvx"


def test_previous_us_close_trades_the_next_local_open():
    leader = _pack(
        ["2024-01-05", "2024-01-08"],
        ["none", "bottom"],
        ["flat", "long"],
        ["down", "down"],
    )
    local = _pack(
        ["2024-01-05", "2024-01-08", "2024-01-09"],
        ["top", "top", "top"],
        ["short", "short", "short"],
        ["up", "up", "up"],
    )
    follow_leader_signal(local, leader)
    assert local["daily"]["price_state"] == ["up", "up", "up"]
    assert local["daily"]["narrative"][1] == "bottom"
    assert local["long"]["positions"][0] == "flat"
    assert local["long"]["positions"][1] == "long"
    sim = simulate_positions(
        local["dates"],
        [100.0, 100.0, 100.0],
        [100.0, 101.0, 102.0],
        local["long"]["positions"],
        [False, False, False],
        fee_bps=0.0,
    )
    assert sim.positions_held[1] == 0
    assert sim.positions_held[2] == 1


def test_signal_on_a_local_holiday_fills_the_next_local_open():
    leader = _pack(
        ["2024-01-05", "2024-01-08"],
        ["none", "bottom"],
        ["flat", "long"],
        ["down", "down"],
    )
    local = _pack(
        ["2024-01-05", "2024-01-09"],
        ["top", "top"],
        ["flat", "flat"],
        ["up", "up"],
    )
    follow_leader_signal(local, leader)
    assert local["long"]["positions"][0] == "long"
    sim = simulate_positions(
        local["dates"],
        [100.0, 100.0],
        [100.0, 110.0],
        local["long"]["positions"],
        [False, False],
        fee_bps=0.0,
    )
    assert sim.positions_held[1] == 1


def test_invalidate_leader_cache_drops_matching_entries():
    spx_follow._leader_cache.clear()
    spx_follow._leader_cache[("root", "us_spx_vix", "settings", "2026-11-20")] = {"dates": []}
    spx_follow._leader_cache[("root", "hk_hscei_vhscei", "settings", "2026-11-20")] = {"dates": []}
    invalidate_leader_cache_for("us_spx_vix")
    assert ("root", "us_spx_vix", "settings", "2026-11-20") not in spx_follow._leader_cache
    assert ("root", "hk_hscei_vhscei", "settings", "2026-11-20") in spx_follow._leader_cache
    invalidate_leader_cache_for(None)
    assert spx_follow._leader_cache == {}


def test_follower_reloads_leader_when_last_date_advances(tmp_path, monkeypatch):
    """旧 leader 停在 11-20=bottom 时，标普多出 11-23 后 follower 末日必须变 none。"""
    spx_follow._leader_cache.clear()
    leader_dates = {"us_spx_vix": ["2026-11-19", "2026-11-20"]}
    compute_calls: list[str] = []

    def fake_read(market_id, data_dir):
        if market_id == "us_spx_vix":
            return _bars(leader_dates["us_spx_vix"])
        return _bars(["2026-11-19", "2026-11-20", "2026-11-23"])

    def fake_compute(bars, settings):
        dates = [pd.Timestamp(d).strftime("%Y-%m-%d") for d in bars["date"]]
        compute_calls.append(dates[-1])
        narr = ["bottom" if d == "2026-11-20" else "none" for d in dates]
        pos = ["long" if n == "bottom" else "flat" for n in narr]
        return _pack(dates, narr, pos, ["down"] * len(dates))

    monkeypatch.setattr("strategy.spx_follow.read_bars", fake_read)
    monkeypatch.setattr("strategy.spx_follow.compute_p_v_link", fake_compute)
    settings = SimpleNamespace(p_v_link="pv")

    first = compute_market_p_v_link(
        _bars(["2026-11-19", "2026-11-20", "2026-11-23"]),
        settings,
        "us_ndx_vxn",
        tmp_path,
    )
    assert first["daily"]["narrative"][-1] == "bottom"
    # local NDX then leader SPX (cached at 11-20)
    assert compute_calls == ["2026-11-23", "2026-11-20"]

    leader_dates["us_spx_vix"] = ["2026-11-19", "2026-11-20", "2026-11-23"]
    second = compute_market_p_v_link(
        _bars(["2026-11-19", "2026-11-20", "2026-11-23"]),
        settings,
        "us_ndx_vxn",
        tmp_path,
    )
    assert second["daily"]["narrative"][-1] == "none"
    # local NDX again, then leader miss → recompute at 11-23
    assert compute_calls == ["2026-11-23", "2026-11-20", "2026-11-23", "2026-11-23"]


def test_upsert_bars_invalidates_leader_cache(tmp_path):
    spx_follow._leader_cache.clear()
    spx_follow._leader_cache[("root", "us_spx_vix", "settings", "2026-11-20")] = {"dates": []}
    from storage.parquet_store import upsert_bars

    upsert_bars("us_spx_vix", _bars(["2026-11-23"]), tmp_path)
    assert spx_follow._leader_cache == {}


def test_order_markets_leaders_before_followers():
    markets = [
        SimpleNamespace(id="us_ndx_vxn", board="index"),
        SimpleNamespace(id="us_dji_vxd", board="index"),
        SimpleNamespace(id="us_spx_vix", board="index"),
        SimpleNamespace(id="us_mstr_bitvx", board="us_equity"),
        SimpleNamespace(id="us_ibit_bitvx", board="asset"),
    ]
    ordered = order_markets_for_signal_follow(markets)
    ids = [m.id for m in ordered]
    assert ids.index("us_spx_vix") < ids.index("us_ndx_vxn")
    assert ids.index("us_spx_vix") < ids.index("us_dji_vxd")
    assert ids.index("us_ibit_bitvx") < ids.index("us_mstr_bitvx")
