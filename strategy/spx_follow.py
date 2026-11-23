# -*- coding: utf-8 -*-
"""跟随市场的 P_V_LINK：本地行情字段不动，叙事与三本账换成 leader 信号。"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from config import PROJECT_ROOT, Settings
from storage.parquet_store import read_bars
from strategy.p_v_link import (
    SIGNAL_FOLLOW_LEADER,
    compute_p_v_link,
    follow_leader_signal,
)

_leader_cache: dict[tuple[str, str, object], dict] = {}


def compute_market_p_v_link(
    bars: pd.DataFrame,
    settings: Settings,
    market_id: str,
    data_dir: Path | None = None,
) -> dict:
    """本地计算；跟随市场再把叙事和三本账换成对应 leader 信号。"""
    local = compute_p_v_link(bars, settings)
    leader_id = SIGNAL_FOLLOW_LEADER.get(market_id)
    if leader_id is None:
        return local
    root = data_dir or (PROJECT_ROOT / "data")
    key = (str(root.resolve()), leader_id, settings.p_v_link)
    leader = _leader_cache.get(key)
    if leader is None:
        leader_bars = read_bars(leader_id, root)
        if leader_bars.empty:
            raise RuntimeError(f"missing {leader_id} bars; cannot follow its signals")
        leader = compute_p_v_link(leader_bars, settings)
        _leader_cache[key] = leader
    return follow_leader_signal(local, leader)
