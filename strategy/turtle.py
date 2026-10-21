"""海龟 mid / long：盘中通道、单位头寸、2N 止损。"""

from __future__ import annotations

from typing import Any

import pandas as pd

from config import TurtleSettings, TurtleVariant
from strategy.p_v_link import donchian_upper_lower, true_range


def wilder_atr(high: pd.Series, low: pd.Series, close: pd.Series, n: int) -> pd.Series:
    """Wilder ATR，值只含到昨日为止的真实波幅。样本不足时为 NaN。"""
    tr = true_range(high, low, close)
    values: list[float | None] = []
    seed: list[float] = []
    current: float | None = None
    for raw in tr:
        values.append(None if current is None else float(current))
        if pd.isna(raw):
            continue
        number = float(raw)
        if current is None:
            seed.append(number)
            if len(seed) == n:
                current = sum(seed) / n
        else:
            current = (current * (n - 1) + number) / n
    return pd.Series(values, index=high.index, dtype="float64")


class _Book:
    def __init__(self, equity: float) -> None:
        self.equity = equity
        self.side = 0
        self.units: list[dict[str, float]] = []
        self.stop: float | None = None
        self.trade_equity: float | None = None

    @property
    def signed_shares(self) -> float:
        if self.side == 0:
            return 0.0
        return self.side * sum(unit["shares"] for unit in self.units)

    @property
    def unit_count(self) -> int:
        return self.side * len(self.units)


def _orders(book: _Book, variant_settings: TurtleSettings, entry_up, entry_lo, exit_up, exit_lo) -> list[tuple[str, str, float]]:
    orders: list[tuple[str, str, float]] = []
    if book.side == 0:
        if pd.notna(entry_up):
            orders.append(("open", "buy", float(entry_up)))
        if pd.notna(entry_lo):
            orders.append(("open", "sell", float(entry_lo)))
        return orders
    if book.side > 0:
        levels: list[tuple[str, float]] = []
        if book.stop is not None:
            levels.append(("stop", book.stop))
        if pd.notna(exit_lo):
            levels.append(("close", float(exit_lo)))
        if levels:
            kind, price = max(levels, key=lambda item: item[1])
            orders.append((kind, "sell", price))
        if len(book.units) < variant_settings.max_units:
            last = book.units[-1]
            orders.append(("add", "buy", last["price"] + variant_settings.add_n * last["n"]))
        return orders
    levels = []
    if book.stop is not None:
        levels.append(("stop", book.stop))
    if pd.notna(exit_up):
        levels.append(("close", float(exit_up)))
    if levels:
        kind, price = min(levels, key=lambda item: item[1])
        orders.append((kind, "buy", price))
    if len(book.units) < variant_settings.max_units:
        last = book.units[-1]
        orders.append(("add", "sell", last["price"] - variant_settings.add_n * last["n"]))
    return orders


def _reachable(side: str, price: float, high: float, low: float) -> bool:
    if side == "buy":
        return high >= price
    return low <= price


def _fill_price(side: str, price: float, open_: float) -> float:
    if side == "buy" and open_ >= price:
        return open_
    if side == "sell" and open_ <= price:
        return open_
    return price


def _apply_fill(
    book: _Book,
    kind: str,
    side: str,
    price: float,
    cursor: float,
    *,
    day_equity: float,
    atr: float,
    settings: TurtleSettings,
    fee_rate: float,
) -> tuple[float, dict[str, Any] | None, bool]:
    """把仓位从 cursor 走到成交价，扣费，并返回新 cursor、fill、这笔是否结束。"""
    book.equity += book.signed_shares * (price - cursor)
    sign = 1 if side == "buy" else -1
    done = False
    if kind in {"open", "add"}:
        if not (atr > 0 and day_equity > 0):
            return cursor, None, False
        shares = settings.risk_pct * day_equity / atr
        if kind == "open":
            book.trade_equity = book.equity
            book.units = []
            book.side = sign
        book.equity -= shares * price * fee_rate
        book.units.append({"shares": shares, "price": price, "n": atr})
        book.stop = price - settings.stop_n * atr if sign > 0 else price + settings.stop_n * atr
    else:
        closing = abs(book.signed_shares)
        book.equity -= closing * price * fee_rate
        book.units = []
        book.side = 0
        book.stop = None
        done = True
        shares = closing
    fill = {
        "side": side,
        "kind": kind,
        "shares": float(shares),
        "price": float(price),
        "units_after": book.unit_count,
    }
    return price, fill, done


def _run_variant(
    dates: list[str],
    open_: pd.Series,
    high: pd.Series,
    low: pd.Series,
    close: pd.Series,
    atr: pd.Series,
    entry_up: pd.Series,
    entry_lo: pd.Series,
    exit_up: pd.Series,
    exit_lo: pd.Series,
    settings: TurtleSettings,
    variant: TurtleVariant,
) -> dict[str, Any]:
    fee_rate = 2.0 / 10_000.0
    real = _Book(1.0)
    shadow = _Book(1.0)
    skip_next = False
    fills: list[dict[str, Any]] = []
    stops: list[float | None] = []
    prev_close: float | None = None

    for i, day in enumerate(dates):
        bar_open = float(open_.iloc[i])
        bar_high = float(high.iloc[i])
        bar_low = float(low.iloc[i])
        bar_close = float(close.iloc[i])
        atr_i = atr.iloc[i]
        atr_value = None if pd.isna(atr_i) else float(atr_i)
        start_stop = real.stop
        was_in = real.side != 0
        exit_stop = start_stop
        day_equity = real.equity
        shadow_equity = shadow.equity
        active = shadow if shadow.side != 0 or (real.side == 0 and skip_next and variant.skip_winner) else real
        origin = prev_close if prev_close is not None else bar_open
        cursors = {id(real): origin, id(shadow): origin}
        sizing = {id(real): day_equity, id(shadow): shadow_equity}
        fired: dict[int, set[tuple[str, str, float]]] = {id(real): set(), id(shadow): set()}
        for _ in range(12):
            book = active
            cursor = cursors[id(book)]
            pending = []
            for kind, side, price in _orders(book, settings, entry_up.iloc[i], entry_lo.iloc[i], exit_up.iloc[i], exit_lo.iloc[i]):
                key = (kind, side, round(price, 8))
                if key in fired[id(book)] or not _reachable(side, price, bar_high, bar_low):
                    continue
                pending.append((abs(_fill_price(side, price, bar_open) - bar_open), 0 if kind in {"stop", "close"} else 1 if kind == "add" else 2, kind, side, price, key))
            if not pending:
                break
            pending.sort()
            _, _, kind, side, price, key = pending[0]
            fired[id(book)].add(key)
            filled_at = _fill_price(side, price, bar_open)
            if book is real and kind in {"stop", "close"}:
                exit_stop = book.stop
            cursor, fill, done = _apply_fill(
                book, kind, side, filled_at, cursor,
                day_equity=sizing[id(book)],
                atr=0.0 if atr_value is None else atr_value,
                settings=settings,
                fee_rate=fee_rate,
            )
            cursors[id(book)] = cursor
            if fill is None:
                break
            if book is real:
                fill["date"] = day
                fills.append(fill)
            if done and variant.skip_winner and book.side == 0:
                skip_next = book.equity > (book.trade_equity or book.equity)
                if book is real and skip_next:
                    active = shadow
        for book in (real, shadow):
            book.equity += book.signed_shares * (bar_close - cursors[id(book)])

        if real.side != 0:
            stops.append(real.stop)
        elif was_in:
            stops.append(exit_stop)
        else:
            stops.append(None)
        prev_close = bar_close

    return {
        "fills": fills,
        "stop": stops,
        "entry_upper": [None if pd.isna(v) else float(v) for v in entry_up],
        "entry_lower": [None if pd.isna(v) else float(v) for v in entry_lo],
        "exit_upper": [None if pd.isna(v) else float(v) for v in exit_up],
        "exit_lower": [None if pd.isna(v) else float(v) for v in exit_lo],
    }


def compute_turtle(bars: pd.DataFrame, settings: TurtleSettings) -> dict[str, Any]:
    """对整段 bars 做海龟。缺 open 时用 close，缺 high/low 时也用 close。"""
    df = bars.copy()
    df["date"] = pd.to_datetime(df["date"]).dt.normalize()
    df = df.sort_values("date").reset_index(drop=True)
    close = df["underlying_close"].astype(float)
    open_ = df["underlying_open"].astype(float) if "underlying_open" in df.columns else close
    high = df["underlying_high"].astype(float) if "underlying_high" in df.columns else close
    low = df["underlying_low"].astype(float) if "underlying_low" in df.columns else close
    open_ = open_.fillna(close)
    high = high.fillna(close)
    low = low.fillna(close)
    dates = [d.strftime("%Y-%m-%d") for d in df["date"]]
    atr = wilder_atr(high, low, close, settings.atr_n)
    out: dict[str, Any] = {"dates": dates}
    for name, variant in (("mid", settings.mid), ("long", settings.long)):
        entry_up, entry_lo = donchian_upper_lower(high, low, variant.entry_n)
        exit_up, exit_lo = donchian_upper_lower(high, low, variant.exit_n)
        out[name] = _run_variant(
            dates, open_, high, low, close, atr,
            entry_up, entry_lo, exit_up, exit_lo, settings, variant,
        )
    return out
