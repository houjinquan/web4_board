# -*- coding: utf-8 -*-
"""Write backtest comparison Excel (summary + pivots)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from backtest.config import ATR_KINDS, STRATEGIES
from config import load_markets

METRIC_COLS = (
    "total_return",
    "annualized_return",
    "sharpe",
    "max_drawdown",
    "buy_hold_total_return",
    "buy_hold_annualized_return",
    "buy_hold_max_drawdown",
    "n_trades",
    "win_rate",
    "open_fallback_count",
    "start",
    "end",
    "n_days",
    "open_position",
)

SUMMARY_ZH: dict[str, str] = {
    "market_id": "市场ID",
    "atr_kind": "账本",
    "strategy": "策略",
    "book": "仓位簿",
    "fee_bps": "费率(bp)",
    "total_return": "总收益",
    "annualized_return": "年化收益",
    "sharpe": "夏普比率",
    "max_drawdown": "最大回撤",
    "buy_hold_total_return": "买入持有总收益",
    "buy_hold_annualized_return": "买入持有年化",
    "buy_hold_max_drawdown": "买入持有最大回撤",
    "n_trades": "交易次数",
    "win_rate": "胜率",
    "open_fallback_count": "开盘价回退次数",
    "start": "起始日",
    "end": "结束日",
    "n_days": "交易日数",
    "open_position": "期末仓位",
}

ATR_ZH = {"close": "收盘账", "tr": "标准账(TR)"}
STRATEGY_ZH = {
    "short": "只空",
    "long": "只多",
    "ls": "多空(反手关)",
    "ls_rev_all": "多空(三反手全开)",
}

SHEET_TABS = {
    "summary": "汇总_summary",
    "pivot_return": "年化_pivot_return",
    "pivot_sharpe": "夏普_pivot_sharpe",
    "pivot_mdd": "回撤_pivot_mdd",
}


def rows_to_frame(rows: list[dict[str, Any]]) -> pd.DataFrame:
    if not rows:
        cols = [
            "market_id",
            "atr_kind",
            "strategy",
            "book",
            "fee_bps",
            *METRIC_COLS,
        ]
        return pd.DataFrame(columns=cols)
    df = pd.DataFrame(rows)
    ordered = [
        c
        for c in (
            "market_id",
            "atr_kind",
            "strategy",
            "book",
            "fee_bps",
            *METRIC_COLS,
        )
        if c in df.columns
    ]
    extra = [c for c in df.columns if c not in ordered]
    return df[ordered + extra]


def _market_label(market_id: str, display: dict[str, str]) -> str:
    name = display.get(market_id)
    return f"{name} ({market_id})" if name else market_id


def _pivot_col_zh(key: str) -> str:
    if "|" not in key:
        return key
    atr, strat = key.split("|", 1)
    return f"{ATR_ZH.get(atr, atr)}|{STRATEGY_ZH.get(strat, strat)}"


def _pivot(df: pd.DataFrame, value: str) -> pd.DataFrame:
    if df.empty:
        return pd.DataFrame()
    work = df.copy()
    work["col"] = work["atr_kind"].astype(str) + "|" + work["strategy"].astype(str)
    col_order = [f"{a}|{s}" for a in ATR_KINDS for s in STRATEGIES]
    piv = work.pivot_table(
        index="market_id",
        columns="col",
        values=value,
        aggfunc="first",
    )
    cols = [c for c in col_order if c in piv.columns] + [
        c for c in piv.columns if c not in col_order
    ]
    return piv.reindex(columns=cols)


def write_excel(payload: dict[str, Any], path: Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    df = rows_to_frame(payload.get("rows") or [])
    from openpyxl import Workbook

    wb = Workbook()
    # drop the blank default sheet after we add real ones
    default = wb.active
    _write_summary_sheet_wb(wb, df, SHEET_TABS["summary"])
    _write_pivot_sheet_wb(wb, _pivot(df, "annualized_return"), SHEET_TABS["pivot_return"])
    _write_pivot_sheet_wb(wb, _pivot(df, "sharpe"), SHEET_TABS["pivot_sharpe"])
    _write_pivot_sheet_wb(wb, _pivot(df, "max_drawdown"), SHEET_TABS["pivot_mdd"])
    if default is not None and default.title not in SHEET_TABS.values():
        wb.remove(default)
    wb.save(path)
    return path


def _write_summary_sheet_wb(wb, df: pd.DataFrame, sheet_name: str) -> None:
    ws = wb.create_sheet(sheet_name)
    cols = [str(c) for c in df.columns]
    ws.append([SUMMARY_ZH.get(c, c) for c in cols])
    ws.append(cols)
    for row in df.itertuples(index=False, name=None):
        ws.append(list(row))


def _write_pivot_sheet_wb(wb, piv: pd.DataFrame, sheet_name: str) -> None:
    ws = wb.create_sheet(sheet_name)
    display = {m.id: m.display_name for m in load_markets()}
    en_cols = [str(c) for c in piv.columns]
    zh_cols = [_pivot_col_zh(c) for c in en_cols]
    ws.append(["市场 (market_id)", *zh_cols])
    ws.append(["market_id", *en_cols])
    for market_id, row in piv.iterrows():
        ws.append([_market_label(str(market_id), display), *row.tolist()])
