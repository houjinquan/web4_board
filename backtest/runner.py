# -*- coding: utf-8 -*-
"""Run strategy1 backtests across markets / books / reverse modes."""

from __future__ import annotations

from dataclasses import asdict, replace
from datetime import date
from pathlib import Path
from typing import Any, Iterable

import pandas as pd

from backtest.config import ATR_KINDS, STRATEGIES, BacktestConfig
from backtest.engine import result_to_summary, simulate_positions
from config import PROJECT_ROOT, Settings, load_markets, load_settings
from metrics.strategy1 import compute_strategy1
from storage.parquet_store import read_bars


def bars_from_start(bars: pd.DataFrame, start: date | None) -> pd.DataFrame:
    """Hard-truncate bars to ``date >= start`` (inclusive). ``None`` = no filter."""
    if start is None or bars.empty:
        return bars
    dates = pd.to_datetime(bars["date"]).dt.normalize()
    return bars.loc[dates >= pd.Timestamp(start)].copy()


def _settings_pair(settings: Settings) -> tuple[Settings, Settings]:
    """Return (default, all_reverse_on).

    short/long/ls 沿用传入 settings（含 ls_reverse_* 默认）；
    ls_rev_all 强制三反手全开。
    """
    st = settings.strategy1
    default = settings
    all_on = replace(
        settings,
        strategy1=replace(
            st,
            ls_reverse_short_slaughter=True,
            ls_reverse_up_stable=True,
            ls_reverse_dull_knife=True,
        ),
    )
    return default, all_on


def _book_for_strategy(strategy: str) -> str:
    if strategy == "ls_rev_all":
        return "ls"
    if strategy in {"short", "long", "ls"}:
        return strategy
    raise ValueError(f"unknown strategy {strategy!r}")


def _ohlc_lists(bars: pd.DataFrame) -> tuple[list, list]:
    work = bars.copy()
    work["date"] = pd.to_datetime(work["date"]).dt.normalize()
    work = work.sort_values("date").reset_index(drop=True)
    opens = (
        work["underlying_open"].tolist()
        if "underlying_open" in work.columns
        else [None] * len(work)
    )
    closes = work["underlying_close"].tolist()
    return opens, closes


def _row_from_full(
    full: dict[str, Any],
    *,
    market_id: str,
    atr_kind: str,
    strategy: str,
    opens: list,
    closes: list,
    cfg: BacktestConfig,
) -> dict[str, Any]:
    book = _book_for_strategy(strategy)
    sim = simulate_positions(
        full["dates"],
        opens,
        closes,
        full[book]["positions"],
        full["warmup"],
        fee_bps=cfg.fee_bps,
    )
    summary = result_to_summary(sim)
    return {
        "market_id": market_id,
        "atr_kind": atr_kind,
        "strategy": strategy,
        "book": book,
        "fee_bps": cfg.fee_bps,
        **summary,
    }


def run_one(
    bars: pd.DataFrame,
    *,
    market_id: str,
    atr_kind: str,
    strategy: str,
    settings: Settings,
    cfg: BacktestConfig | None = None,
) -> dict[str, Any]:
    """Backtest one market × atr_kind × strategy."""
    cfg = cfg or BacktestConfig()
    default, all_on = _settings_pair(settings)
    use = all_on if strategy == "ls_rev_all" else default
    full = compute_strategy1(bars, use, atr_kind=atr_kind)
    opens, closes = _ohlc_lists(bars)
    return _row_from_full(
        full,
        market_id=market_id,
        atr_kind=atr_kind,
        strategy=strategy,
        opens=opens,
        closes=closes,
        cfg=cfg,
    )


def run_market(
    bars: pd.DataFrame,
    *,
    market_id: str,
    settings: Settings | None = None,
    cfg: BacktestConfig | None = None,
    atr_kinds: Iterable[str] = ATR_KINDS,
    strategies: Iterable[str] = STRATEGIES,
) -> list[dict[str, Any]]:
    settings = settings or load_settings()
    cfg = cfg or BacktestConfig()
    default, all_on = _settings_pair(settings)
    opens, closes = _ohlc_lists(bars)
    strat_list = list(strategies)
    rows: list[dict[str, Any]] = []
    for atr_kind in atr_kinds:
        need_default = any(s != "ls_rev_all" for s in strat_list)
        need_all_on = any(s == "ls_rev_all" for s in strat_list)
        full_default = (
            compute_strategy1(bars, default, atr_kind=atr_kind) if need_default else None
        )
        full_all_on = (
            compute_strategy1(bars, all_on, atr_kind=atr_kind) if need_all_on else None
        )
        for strategy in strat_list:
            full = full_all_on if strategy == "ls_rev_all" else full_default
            assert full is not None
            rows.append(
                _row_from_full(
                    full,
                    market_id=market_id,
                    atr_kind=atr_kind,
                    strategy=strategy,
                    opens=opens,
                    closes=closes,
                    cfg=cfg,
                )
            )
    return rows


def run_all_markets(
    *,
    data_dir: Path | None = None,
    settings: Settings | None = None,
    cfg: BacktestConfig | None = None,
    market_ids: Iterable[str] | None = None,
    start: date | None = None,
) -> dict[str, Any]:
    settings = settings or load_settings()
    cfg = cfg or BacktestConfig()
    data_dir = data_dir or (PROJECT_ROOT / "data")
    markets = load_markets()
    if market_ids is not None:
        want = set(market_ids)
        markets = [m for m in markets if m.id in want]

    rows: list[dict[str, Any]] = []
    skipped: list[dict[str, str]] = []
    for m in markets:
        bars = bars_from_start(read_bars(m.id, data_dir), start)
        if bars.empty:
            skipped.append({"market_id": m.id, "reason": "empty_bars"})
            continue
        rows.extend(run_market(bars, market_id=m.id, settings=settings, cfg=cfg))

    return {
        "config": asdict(cfg),
        "strategies": list(STRATEGIES),
        "atr_kinds": list(ATR_KINDS),
        "rows": rows,
        "skipped": skipped,
    }
