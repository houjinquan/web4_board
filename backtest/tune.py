# -*- coding: utf-8 -*-
"""试参：已提交参数 vs 一个新值的回测对比，以及保留时写回配置。"""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from typing import Any

import pandas as pd

from backtest.config import STRATEGIES, BacktestConfig
from backtest.engine import simulate_positions
from backtest.runner import _book_for_strategy, _ohlc_lists, _settings_pair
from backtest.tune_windows import windows_from_simulation
from config import Settings, load_markets
from metrics.build_cache import (
    rebuild_market_cache,
    rebuild_summary,
    write_market_cache,
    write_summary_cache,
)
from storage.file_lock import RefreshLock
from strategy.p_v_link import compute_p_v_link
from strategy.tune_params import validate_tune_value


class TuneLockError(RuntimeError):
    """刷新锁占用，保留不得改配置。"""


def _draft_settings(settings: Settings, parameter: str, value: int) -> Settings:
    return replace(settings, p_v_link=replace(settings.p_v_link, **{parameter: value}))


def _windows_for(bars: pd.DataFrame, settings: Settings, strategies: list[str]) -> dict[str, dict]:
    default, all_on = _settings_pair(settings)
    opens, closes = _ohlc_lists(bars)
    need_default = any(name != "ls_rev_all" for name in strategies)
    need_all = any(name == "ls_rev_all" for name in strategies)
    full_default = compute_p_v_link(bars, default) if need_default else None
    full_all = compute_p_v_link(bars, all_on) if need_all else None
    cfg = BacktestConfig()
    out: dict[str, dict] = {}
    for strategy in strategies:
        full = full_all if strategy == "ls_rev_all" else full_default
        assert full is not None
        book = _book_for_strategy(strategy)
        sim = simulate_positions(
            full["dates"],
            opens,
            closes,
            full[book]["positions"],
            full["warmup"],
            fee_bps=cfg.fee_bps,
        )
        out[strategy] = windows_from_simulation(sim, settings)
    return out


def compare_tune(
    bars_by_market: dict[str, pd.DataFrame],
    *,
    settings: Settings,
    parameter: str,
    value: int,
    market_ids: list[str],
    strategies: list[str],
) -> dict[str, Any]:
    value = validate_tune_value(parameter, value)
    unknown = [name for name in strategies if name not in STRATEGIES]
    if unknown:
        raise ValueError(f"unknown strategy {unknown[0]!r}")
    draft = _draft_settings(settings, parameter, value)
    cards: list[dict[str, Any]] = []
    for market_id in market_ids:
        bars = bars_by_market.get(market_id)
        if bars is None or bars.empty:
            for strategy in strategies:
                cards.append(
                    {
                        "market_id": market_id,
                        "strategy": strategy,
                        "error": "empty_bars",
                        "windows": None,
                    }
                )
            continue
        before = _windows_for(bars, settings, strategies)
        after = _windows_for(bars, draft, strategies)
        for strategy in strategies:
            windows = {
                code: {"before": before[strategy][code], "after": after[strategy][code]}
                for code in before[strategy]
            }
            cards.append(
                {
                    "market_id": market_id,
                    "strategy": strategy,
                    "error": None,
                    "windows": windows,
                }
            )
    return {
        "parameter": parameter,
        "committed": int(getattr(settings.p_v_link, parameter)),
        "draft": value,
        "cards": cards,
    }


def _write_settings(path: Path, raw: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(raw, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def keep_tune_value(config_path: Path, data_dir: Path, parameter: str, value: int) -> int:
    """写入一个键并重建全部市场 cache。重建失败时把配置文件字节改回去。"""
    from config import load_settings

    value = validate_tune_value(parameter, value)
    data_dir = Path(data_dir)
    if RefreshLock(data_dir / ".refresh.lock").is_held():
        raise TuneLockError(f"refresh lock held: {data_dir / '.refresh.lock'}")
    config_path = Path(config_path)
    draft = _draft_settings(load_settings(config_path.parent), parameter, value)
    payloads = [
        rebuild_market_cache(market.id, data_dir, settings=draft)
        for market in load_markets()
    ]
    original = config_path.read_bytes()
    raw = json.loads(original.decode("utf-8"))
    raw["p_v_link"][parameter] = value
    _write_settings(config_path, raw)
    try:
        for payload in payloads:
            write_market_cache(data_dir, payload)
        write_summary_cache(data_dir, rebuild_summary(data_dir))
    except Exception:
        config_path.write_bytes(original)
        raise
    return value
