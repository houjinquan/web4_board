# -*- coding: utf-8 -*-
"""Run P_V_LINK backtests across markets / books / reverse modes."""

from __future__ import annotations

from dataclasses import asdict, replace
from datetime import date
from pathlib import Path
from typing import Any, Iterable

import pandas as pd

from backtest.config import STRATEGIES, BacktestConfig
from backtest.engine import result_to_summary, simulate_positions
from config import PROJECT_ROOT, Settings, load_markets, load_settings, settings_for_market
from ingest.brk import read_brk
from ingest.inverse_etf import INVERSE_LEG_PAIRS
from strategy.b_v_link import B_V_LINK_IDS, compute_b_v_link, load_leader_dates
from strategy.inverse_leg import INVERSE_LEG_BOOKS, simulate_inverse_leg_result
from strategy.spx_follow import compute_market_p_v_link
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
    st = settings.p_v_link
    default = settings
    all_on = replace(
        settings,
        p_v_link=replace(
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
    strategy: str,
    opens: list,
    closes: list,
    cfg: BacktestConfig,
    data_dir: Path | None = None,
) -> dict[str, Any]:
    book = _book_for_strategy(strategy)
    if market_id in INVERSE_LEG_PAIRS and book in INVERSE_LEG_BOOKS:
        root = data_dir or (PROJECT_ROOT / "data")
        sim = simulate_inverse_leg_result(
            full=full,
            book=book,
            market_id=market_id,
            opens=opens,
            closes=closes,
            data_dir=root,
            fee_bps=cfg.fee_bps,
            fill_delay_bars=cfg.fill_delay_bars,
        )
    else:
        sim = simulate_positions(
            full["dates"],
            opens,
            closes,
            full[book]["positions"],
            full["warmup"],
            fee_bps=cfg.fee_bps,
            fill_delay_bars=cfg.fill_delay_bars,
        )
    summary = result_to_summary(sim)
    return {
        "market_id": market_id,
        "atr_kind": "tr",
        "strategy": strategy,
        "book": book,
        "fee_bps": cfg.fee_bps,
        "fill_delay_bars": cfg.fill_delay_bars,
        **summary,
    }


def run_one(
    bars: pd.DataFrame,
    *,
    market_id: str,
    strategy: str,
    settings: Settings,
    cfg: BacktestConfig | None = None,
    data_dir: Path | None = None,
) -> dict[str, Any]:
    """Backtest one market × strategy."""
    cfg = cfg or BacktestConfig()
    default, all_on = _settings_pair(settings)
    use = all_on if strategy == "ls_rev_all" else default
    full = compute_market_p_v_link(bars, use, market_id, data_dir)
    opens, closes = _ohlc_lists(bars)
    return _row_from_full(
        full,
        market_id=market_id,
        strategy=strategy,
        opens=opens,
        closes=closes,
        cfg=cfg,
        data_dir=data_dir,
    )


def _b_v_link_row(
    bars: pd.DataFrame,
    full: dict[str, Any],
    *,
    market_id: str,
    data_dir: Path,
    cfg: BacktestConfig,
) -> dict[str, Any]:
    from backtest.engine import summarize_equity

    book = compute_b_v_link(
        market_id,
        bars,
        full,
        read_brk(data_dir),
        leader_dates=load_leader_dates(data_dir),
        fee_bps=cfg.fee_bps,
        fill_delay_bars=cfg.fill_delay_bars,
    )
    dates = list(full["dates"])
    warmup = list(full.get("warmup") or [False] * len(dates))
    start = next((i for i, flag in enumerate(warmup) if not flag), 0)
    equity = list(book.get("equity") or [])
    if len(equity) != len(dates) or start >= len(dates):
        eq = pd.Series([1.0], dtype=float)
        date_s = pd.Series(dates[start : start + 1] or dates[:1])
    else:
        base = float(equity[start]) if equity[start] else 1.0
        eq = pd.Series([float(v) / base for v in equity[start:]], dtype=float)
        date_s = pd.Series(dates[start:])
    work = bars.copy()
    work["date"] = pd.to_datetime(work["date"]).dt.strftime("%Y-%m-%d")
    close_by = dict(zip(work["date"], work["underlying_close"]))
    close_vals = [close_by.get(day) for day in dates[start : start + len(eq)]]
    bh = None
    if close_vals:
        first = next((float(v) for v in close_vals if v is not None and float(v) > 0), None)
        if first:
            bh = pd.Series(
                [float(v) / first if v is not None and float(v) > 0 else float("nan") for v in close_vals],
                dtype=float,
            ).ffill()
    sleeve = list(book.get("sleeve") or [])
    held_end = 1 if sleeve and sleeve[-1] == "index" else 0
    trades = [
        row
        for row in book.get("trades") or []
        if start < len(dates) and str(row.get("date")) > dates[start]
    ]
    summary = summarize_equity(
        eq,
        date_s,
        buy_hold_equity=bh,
        n_trades=len(trades),
        open_position=held_end,
    )
    return {
        "market_id": market_id,
        "atr_kind": "tr",
        "strategy": "b_v_link",
        "book": "b_v_link",
        "fee_bps": cfg.fee_bps,
        "fill_delay_bars": cfg.fill_delay_bars,
        **summary,
    }


def run_market(
    bars: pd.DataFrame,
    *,
    market_id: str,
    settings: Settings | None = None,
    cfg: BacktestConfig | None = None,
    strategies: Iterable[str] = STRATEGIES,
    data_dir: Path | None = None,
) -> list[dict[str, Any]]:
    settings = settings or load_settings()
    cfg = cfg or BacktestConfig()
    default, all_on = _settings_pair(settings)
    opens, closes = _ohlc_lists(bars)
    strat_list = list(strategies)
    rows: list[dict[str, Any]] = []
    need_default = any(s != "ls_rev_all" for s in strat_list)
    need_all_on = any(s == "ls_rev_all" for s in strat_list)
    full_default = (
        compute_market_p_v_link(bars, default, market_id, data_dir) if need_default else None
    )
    full_all_on = (
        compute_market_p_v_link(bars, all_on, market_id, data_dir) if need_all_on else None
    )
    for strategy in strat_list:
        full = full_all_on if strategy == "ls_rev_all" else full_default
        assert full is not None
        rows.append(
            _row_from_full(
                full,
                market_id=market_id,
                strategy=strategy,
                opens=opens,
                closes=closes,
                cfg=cfg,
                data_dir=data_dir,
            )
        )
    if market_id in B_V_LINK_IDS and full_default is not None and data_dir is not None:
        rows.append(
            _b_v_link_row(
                bars,
                full_default,
                market_id=market_id,
                data_dir=data_dir,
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
        rows.extend(
            run_market(
                bars,
                market_id=m.id,
                settings=settings_for_market(settings, m.id),
                cfg=cfg,
                data_dir=data_dir,
            )
        )

    return {
        "config": asdict(cfg),
        "strategies": list(STRATEGIES),
        "atr_kinds": ["tr"],
        "rows": rows,
        "skipped": skipped,
    }
