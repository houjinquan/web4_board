# -*- coding: utf-8 -*-
"""标普信号跟随：前一美国收盘，下一根当地开盘才成交。"""

from backtest.engine import simulate_positions
from strategy.p_v_link import SIGNAL_FOLLOW_LEADER, SPX_FOLLOWER_IDS, follow_leader_signal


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


def test_followers_are_the_five_agreed_markets():
    assert SPX_FOLLOWER_IDS == {
        "us_dji_vxd",
        "us_ndx_vxn",
        "us_rut_rvx",
        "us_efa_vxefa",
        "jp_n225_jniv",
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
