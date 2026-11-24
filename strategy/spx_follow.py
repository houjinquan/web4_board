# -*- coding: utf-8 -*-
"""跟随市场的 P_V_LINK：本地行情字段不动，叙事与三本账换成 leader 信号。"""

from __future__ import annotations

from pathlib import Path
from typing import Sequence, TypeVar

import pandas as pd

from config import PROJECT_ROOT, Settings
from storage.parquet_store import read_bars
from strategy.p_v_link import (
    SIGNAL_FOLLOW_LEADER,
    compute_p_v_link,
    follow_leader_signal,
)

_leader_cache: dict[tuple[str, str, object, str], dict] = {}

_MarketT = TypeVar("_MarketT")


def _leader_last_date(bars: pd.DataFrame) -> str:
    if bars.empty:
        return ""
    return pd.Timestamp(bars["date"].iloc[-1]).strftime("%Y-%m-%d")


def invalidate_leader_cache_for(market_id: str | None = None) -> None:
    """Drop cached leader packs. ``None`` clears everything; else only that leader_id."""
    if market_id is None:
        _leader_cache.clear()
        return
    for key in [k for k in _leader_cache if k[1] == market_id]:
        del _leader_cache[key]


def order_markets_for_signal_follow(markets: Sequence[_MarketT]) -> list[_MarketT]:
    """Stable order: signal leaders before their followers when both are present."""

    def depth(market_id: str) -> int:
        d = 0
        seen: set[str] = set()
        cur = market_id
        while cur in SIGNAL_FOLLOW_LEADER and cur not in seen:
            seen.add(cur)
            cur = SIGNAL_FOLLOW_LEADER[cur]
            d += 1
        return d

    indexed = list(enumerate(markets))
    indexed.sort(key=lambda item: (depth(item[1].id), item[0]))
    return [m for _, m in indexed]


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
    leader_bars = read_bars(leader_id, root)
    if leader_bars.empty:
        raise RuntimeError(f"missing {leader_id} bars; cannot follow its signals")
    last_date = _leader_last_date(leader_bars)
    key = (str(root.resolve()), leader_id, settings.p_v_link, last_date)
    leader = _leader_cache.get(key)
    if leader is None:
        leader = compute_p_v_link(leader_bars, settings)
        _leader_cache[key] = leader
    return follow_leader_signal(local, leader)
