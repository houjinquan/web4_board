# -*- coding: utf-8 -*-
"""Inverse-leg execution for P_V_LINK paired leveraged ETFs (YINN/YANG, UPRO/SPXU, TQQQ/SQQQ)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Sequence

import pandas as pd

from ingest.inverse_etf import INVERSE_LEG_PAIRS, read_inverse_etf

FEE_BPS = 5.0
INVERSE_LEG_BOOKS = ("short", "ls")


def _num(val: Any) -> float | None:
    if val is None:
        return None
    try:
        number = float(val)
    except (TypeError, ValueError):
        return None
    if number != number or number <= 0:
        return None
    return number


def simulate_inverse_leg(
    *,
    dates: Sequence[str],
    main_opens: Sequence[Any],
    main_closes: Sequence[Any],
    inv_dates: Sequence[str],
    inv_opens: Sequence[Any],
    inv_closes: Sequence[Any],
    positions: Sequence[str],
    warmup: Sequence[bool],
    narratives: Sequence[str],
    main_symbol: str,
    inverse_symbol: str,
    fee_bps: float = FEE_BPS,
    fill_delay_bars: int = 0,
) -> dict[str, Any]:
    """Execute P_V_LINK positions where 'long' buys main ETF and 'short' buys inverse ETF.

    Both legs trade in the NY session (09:30-16:00). Signal at bar i close fills at
    bar i + 1 + fill_delay_bars open, paying ``fee_bps`` per side. Flat, warmup, or
    missing target price stays in cash.
    """
    n = len(dates)
    if not (len(main_opens) == len(main_closes) == len(positions) == n):
        raise ValueError("dates, main OHLC, and positions must share one length")
    fee = float(fee_bps) / 10_000.0

    inv_by_day: dict[str, tuple[float | None, float | None]] = {}
    for i, day in enumerate(inv_dates):
        o = _num(inv_opens[i]) if i < len(inv_opens) else None
        c = _num(inv_closes[i]) if i < len(inv_closes) else None
        if o is None:
            o = c
        inv_by_day[str(day)] = (o, c)

    targets: list[str] = []
    for i in range(n):
        if i < len(warmup) and warmup[i]:
            targets.append("cash")
        elif positions[i] == "long":
            targets.append("main")
        elif positions[i] == "short":
            targets.append("inverse")
        else:
            targets.append("cash")

    delay = max(0, int(fill_delay_bars))
    if delay:
        targets = ["cash"] * delay + targets[:-delay]

    equity = 1.0
    held: str | None = None
    last_price: float | None = None
    entry_equity: float | None = None
    want = "cash"
    pending_narrative = ""
    trades: list[dict[str, Any]] = []
    trade_returns: list[float] = []
    equity_out: list[float] = []
    sleeve_out: list[str] = []

    for i, raw_day in enumerate(dates):
        day = str(raw_day)
        m_open = _num(main_opens[i])
        m_close = _num(main_closes[i])
        if m_open is None:
            m_open = m_close
        i_open, i_close = inv_by_day.get(day, (None, None))

        def open_price(leg: str) -> float | None:
            return m_open if leg == "main" else i_open

        def close_price(leg: str) -> float | None:
            return m_close if leg == "main" else i_close

        def symbol_of(leg: str) -> str:
            return main_symbol if leg == "main" else inverse_symbol

        # 1) Open: mark-to-market held leg, exit if needed, enter new leg if available.
        if held is not None:
            px = open_price(held)
            if px is not None and last_price is not None and last_price > 0:
                equity *= px / last_price
                last_price = px
            if want != held and px is not None:
                equity *= 1.0 - fee
                closed_return = None
                if entry_equity is not None and entry_equity > 0:
                    closed_return = equity / entry_equity - 1.0
                    trade_returns.append(closed_return)
                row: dict[str, Any] = {
                    "date": day,
                    "narrative": pending_narrative,
                    "side": "sell",
                    "action": "close",
                    "position": "flat",
                }
                if closed_return is not None:
                    row["closed_return"] = closed_return
                trades.append(row)
                held = None
                last_price = None
                entry_equity = None

        if held is None and want in ("main", "inverse"):
            px = open_price(want)
            if px is not None:
                equity *= 1.0 - fee
                held = want
                last_price = px
                entry_equity = equity
                trades.append(
                    {
                        "date": day,
                        "narrative": pending_narrative,
                        "side": "buy",
                        "action": "open",
                        "position": symbol_of(want),
                    }
                )

        # 2) Close: mark-to-market held leg.
        if held is not None:
            px = close_price(held)
            if px is not None and last_price is not None and last_price > 0:
                equity *= px / last_price
                last_price = px

        equity_out.append(equity)
        sleeve_out.append(held or "cash")

        # 3) Signal at close for next bar's open.
        if targets[i] != want:
            want = targets[i]
            pending_narrative = narratives[i] if i < len(narratives) else ""

    return {
        "dates": [str(d) for d in dates],
        "equity": equity_out,
        "sleeve": sleeve_out,
        "trades": trades,
        "trade_returns": trade_returns,
    }


def _inverse_frame_lists(frame: pd.DataFrame | None) -> tuple[list[str], list[Any], list[Any]]:
    if frame is None or frame.empty:
        return [], [], []
    work = frame.copy()
    work["date"] = pd.to_datetime(work["date"]).dt.strftime("%Y-%m-%d")
    work = work.sort_values("date").drop_duplicates("date", keep="last")
    opens = work["open"].tolist() if "open" in work.columns else work["close"].tolist()
    return work["date"].tolist(), opens, work["close"].tolist()


def attach_inverse_leg_books(
    pv: dict[str, Any],
    bars: pd.DataFrame,
    market_id: str,
    data_dir: Path | None,
    *,
    fee_bps: float = FEE_BPS,
    fill_delay_bars: int = 0,
) -> dict[str, Any]:
    """Attach precomputed inverse-leg equity/sleeve/trades onto 'ls' and 'short' books."""
    pair = INVERSE_LEG_PAIRS.get(market_id)
    if pair is None or data_dir is None or bars.empty or not pv.get("dates"):
        return pv
    main_symbol, inverse_symbol = pair
    inv_frame = read_inverse_etf(inverse_symbol, data_dir)
    inv_dates, inv_opens, inv_closes = _inverse_frame_lists(inv_frame)

    work = bars.copy()
    work["date"] = pd.to_datetime(work["date"]).dt.strftime("%Y-%m-%d")
    by_day = work.drop_duplicates("date", keep="last").set_index("date")
    dates = list(pv["dates"])
    opens = [
        by_day["underlying_open"].get(day) if "underlying_open" in by_day.columns else None
        for day in dates
    ]
    closes = [
        by_day["underlying_close"].get(day) if "underlying_close" in by_day.columns else None
        for day in dates
    ]
    warmup = list(pv.get("warmup") or [False] * len(dates))
    narratives = list((pv.get("daily") or {}).get("narrative") or ["none"] * len(dates))

    pv["main_symbol"] = main_symbol
    pv["inverse_symbol"] = inverse_symbol
    for book_key in INVERSE_LEG_BOOKS:
        book = pv.get(book_key)
        if not isinstance(book, dict):
            continue
        positions = list(book.get("positions") or [])
        if len(positions) != len(dates):
            continue
        sim = simulate_inverse_leg(
            dates=dates,
            main_opens=opens,
            main_closes=closes,
            inv_dates=inv_dates,
            inv_opens=inv_opens,
            inv_closes=inv_closes,
            positions=positions,
            warmup=warmup,
            narratives=narratives,
            main_symbol=main_symbol,
            inverse_symbol=inverse_symbol,
            fee_bps=fee_bps,
            fill_delay_bars=fill_delay_bars,
        )
        book["equity"] = sim["equity"]
        book["sleeve"] = sim["sleeve"]
        book["trades"] = sim["trades"]
        book["main_symbol"] = main_symbol
        book["inverse_symbol"] = inverse_symbol
    return pv


def simulate_inverse_leg_result(
    *,
    full: dict[str, Any],
    book: str,
    market_id: str,
    opens: Sequence[Any],
    closes: Sequence[Any],
    data_dir: Path,
    fee_bps: float = FEE_BPS,
    fill_delay_bars: int = 0,
):
    """Return a backtest.engine.SimulateResult for an inverse-leg pair book."""
    from backtest.engine import SimulateResult

    main_symbol, inverse_symbol = INVERSE_LEG_PAIRS[market_id]
    inv_dates, inv_opens, inv_closes = _inverse_frame_lists(
        read_inverse_etf(inverse_symbol, data_dir)
    )
    dates = list(full["dates"])
    warmup = list(full.get("warmup") or [False] * len(dates))
    narratives = list((full.get("daily") or {}).get("narrative") or ["none"] * len(dates))
    sim = simulate_inverse_leg(
        dates=dates,
        main_opens=opens,
        main_closes=closes,
        inv_dates=inv_dates,
        inv_opens=inv_opens,
        inv_closes=inv_closes,
        positions=list(full[book]["positions"]),
        warmup=warmup,
        narratives=narratives,
        main_symbol=main_symbol,
        inverse_symbol=inverse_symbol,
        fee_bps=fee_bps,
        fill_delay_bars=fill_delay_bars,
    )
    start = next((i for i, flag in enumerate(warmup) if not flag), 0)
    bh_equity: list[float] = []
    base_close: float | None = None
    last_bh = 1.0
    for i, c in enumerate(closes):
        val = _num(c)
        if i < start:
            bh_equity.append(1.0)
            continue
        if base_close is None and val is not None:
            base_close = val
        if base_close is not None and val is not None:
            last_bh = val / base_close
        bh_equity.append(last_bh)
    pos_held = [
        1 if s == "main" else (-1 if s == "inverse" else 0)
        for s in sim["sleeve"]
    ]
    tr = sim["trade_returns"]
    win_rate = (sum(1 for r in tr if r > 0) / len(tr)) if tr else None
    return SimulateResult(
        dates=dates,
        equity=sim["equity"],
        buy_hold_equity=bh_equity,
        positions_held=pos_held,
        metrics_start_index=start,
        open_fallback_count=0,
        n_trades=len(sim["trades"]),
        win_rate=win_rate,
        held_end=pos_held[-1] if pos_held else 0,
        trade_returns=tr,
        fills=sim["trades"],
    )
