# -*- coding: utf-8 -*-
"""五只指数的 P_V_LINK 买卖跟标普 500，本地行情字段不动。"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from config import PROJECT_ROOT, Settings
from storage.parquet_store import read_bars
from strategy.p_v_link import (
    SPX_FOLLOWER_IDS,
    SPX_LEADER_ID,
    compute_p_v_link,
    follow_leader_signal,
)

_leader_cache: dict[tuple[str, object], dict] = {}


def compute_market_p_v_link(
    bars: pd.DataFrame,
    settings: Settings,
    market_id: str,
    data_dir: Path | None = None,
) -> dict:
    """本地计算；跟随市场再把叙事和三本账换成标普信号。"""
    local = compute_p_v_link(bars, settings)
    if market_id not in SPX_FOLLOWER_IDS:
        return local
    root = data_dir or (PROJECT_ROOT / "data")
    key = (str(root.resolve()), settings.p_v_link)
    leader = _leader_cache.get(key)
    if leader is None:
        leader_bars = read_bars(SPX_LEADER_ID, root)
        if leader_bars.empty:
            raise RuntimeError(f"missing {SPX_LEADER_ID} bars; cannot follow its signals")
        leader = compute_p_v_link(leader_bars, settings)
        _leader_cache[key] = leader
    return follow_leader_signal(local, leader)
