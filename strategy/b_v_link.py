# -*- coding: utf-8 -*-
"""B_V_LINK: long-only sleeve that holds Berkshire while the index book is flat."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import pandas as pd

from strategy.p_v_link import (
    SPX_FOLLOWER_IDS,
    SPX_LEADER_ID,
    _leader_source_indexes,
)

B_V_LINK_IDS = frozenset(
    {
        "us_dji_vxd",
        "us_spx_vix",
        "us_spx_vixeq",
        "us_ndx_vxn",
        "us_rut_rvx",
        "us_efa_vxefa",
        "jp_n225_jniv",
        "hk_hsi_vhsi",
        "hk_hscei_vhscei",
        "us_fxi_vxfxi",
        "us_ewz_vxewz",
        "us_eem_vxeem",
        "us_smh_vxsmh",
        "us_gdx_vxgdx",
    }
)
FEE_BPS = 5.0

_NY = ZoneInfo("America/New_York")
_TK = ZoneInfo("Asia/Tokyo")
_HK = ZoneInfo("Asia/Hong_Kong")
_UTC = ZoneInfo("UTC")
_US_OPEN = time(9, 30)
_US_CLOSE = time(16, 0)


def _clock(market_id: str) -> tuple[ZoneInfo, time, time]:
    if market_id == "jp_n225_jniv":
        return _TK, time(9, 0), time(15, 0)
    if market_id in {"hk_hsi_vhsi", "hk_hscei_vhscei"}:
        return _HK, time(9, 30), time(16, 0)
    return _NY, _US_OPEN, _US_CLOSE


def _stamp(zone: ZoneInfo, day: str, clock: time) -> datetime:
    return datetime.combine(date.fromisoformat(day), clock, tzinfo=zone).astimezone(_UTC)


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


def empty_b_v_link() -> dict[str, Any]:
    return {
        "markers": [],
        "holds": [],
        "position": "flat",
        "cell": "none",
        "warmup": True,
        "equity": [],
        "sleeve": [],
        "trades": [],
        "brk_close": [],
    }


@dataclass
class _Event:
    ts: datetime
    kind: str
    asset: str
    price: float
    day: str
    target: str = ""
    narrative: str = ""


def simulate_legs(
    *,
    market_id: str,
    index_dates: list[str],
    index_opens: list[Any],
    index_closes: list[Any],
    signal_times: list[datetime],
    targets: list[str],
    narratives: list[str],
    brk_dates: list[str],
    brk_opens: list[Any],
    brk_closes: list[Any],
    fee_bps: float = FEE_BPS,
) -> dict[str, Any]:
    """Exit the held leg at its next open, then enter the new leg at its next open.

    US-session indexes share the 09:30 New York open with BRK-B, so both legs fill together.
    """
    n = len(index_dates)
    if not (len(index_opens) == len(index_closes) == len(signal_times) == len(targets) == n):
        raise ValueError("index legs and signals must share one length")
    fee = float(fee_bps) / 10_000.0
    zone, open_clock, close_clock = _clock(market_id)
    events: list[_Event] = []
    for i, day in enumerate(index_dates):
        opened = _num(index_opens[i])
        closed = _num(index_closes[i])
        if opened is None:
            opened = closed
        if opened is not None:
            events.append(_Event(_stamp(zone, day, open_clock), "open", "index", opened, day))
        if closed is not None:
            events.append(_Event(_stamp(zone, day, close_clock), "close", "index", closed, day))
        events.append(
            _Event(
                signal_times[i],
                "signal",
                "",
                0.0,
                day,
                target=targets[i],
                narrative=narratives[i] if i < len(narratives) else "",
            )
        )
    for i, day in enumerate(brk_dates):
        opened = _num(brk_opens[i]) if i < len(brk_opens) else None
        closed = _num(brk_closes[i]) if i < len(brk_closes) else None
        if opened is None:
            opened = closed
        if opened is not None:
            events.append(_Event(_stamp(_NY, day, _US_OPEN), "open", "brk", opened, day))
        if closed is not None:
            events.append(_Event(_stamp(_NY, day, _US_CLOSE), "close", "brk", closed, day))

    events.sort(key=lambda item: (item.ts, {"open": 0, "close": 1, "signal": 2}[item.kind]))
    equity = 1.0
    held: str | None = None
    last_price: float | None = None
    want: str | None = None
    ready = False
    entry_equity: float | None = None
    pending_narrative = ""
    trades: list[dict[str, Any]] = []
    snapshots: list[tuple[datetime, float, str]] = [(datetime.min.replace(tzinfo=_UTC), 1.0, "cash")]
    sample_at = {
        day: max(_stamp(zone, day, close_clock), _stamp(_NY, day, _US_CLOSE))
        for day in index_dates
    }

    def sell(event: _Event) -> None:
        nonlocal equity, held, last_price, ready, entry_equity
        equity *= 1.0 - fee
        closed_return = None
        if entry_equity is not None and entry_equity > 0:
            closed_return = equity / entry_equity - 1.0
        entry_equity = None
        held = None
        last_price = None
        ready = True
        row: dict[str, Any] = {
            "date": event.day,
            "narrative": pending_narrative,
            "side": "sell",
            "action": "close",
            "position": "flat",
        }
        if closed_return is not None:
            row["closed_return"] = closed_return
        trades.append(row)

    def buy(event: _Event) -> None:
        nonlocal equity, held, last_price, ready, entry_equity
        equity *= 1.0 - fee
        held = event.asset
        last_price = event.price
        ready = False
        entry_equity = equity
        trades.append(
            {
                "date": event.day,
                "narrative": pending_narrative,
                "side": "buy",
                "action": "open",
                "position": "long" if event.asset == "index" else "brk",
            }
        )

    index = 0
    while index < len(events):
        ts = events[index].ts
        batch: list[_Event] = []
        while index < len(events) and events[index].ts == ts:
            batch.append(events[index])
            index += 1
        opens = [item for item in batch if item.kind == "open"]
        closes = [item for item in batch if item.kind == "close"]
        signals = [item for item in batch if item.kind == "signal"]
        for event in opens:
            if held == event.asset and last_price is not None and last_price > 0:
                equity *= event.price / last_price
                last_price = event.price
            if held == event.asset and want is not None and want != held:
                sell(event)
        for event in opens:
            if held is None and ready and want == event.asset:
                buy(event)
        for event in closes:
            if held == event.asset and last_price is not None and last_price > 0:
                equity *= event.price / last_price
                last_price = event.price
        for event in signals:
            if event.target == "cash":
                target = "cash"
            elif event.target == "long":
                target = "index"
            else:
                target = "brk"
            if target == want:
                continue
            want = target
            pending_narrative = event.narrative or ""
            if held is None and want != "cash":
                ready = True
            elif held is None and want == "cash":
                ready = False
        snapshots.append((ts, equity, held or "cash"))

    equity_out: list[float] = []
    sleeve: list[str] = []
    cursor = 0
    for day in index_dates:
        limit = sample_at[day]
        while cursor + 1 < len(snapshots) and snapshots[cursor + 1][0] <= limit:
            cursor += 1
        equity_out.append(snapshots[cursor][1])
        sleeve.append(snapshots[cursor][2])
    return {"equity": equity_out, "sleeve": sleeve, "trades": trades}


def _index_holds(dates: list[str], sleeve: list[str]) -> list[dict[str, str]]:
    holds: list[dict[str, str]] = []
    start: str | None = None
    previous: str | None = None
    for day, name in zip(dates, sleeve):
        if name == "index" and start is None:
            start = day
        elif name != "index" and start is not None:
            holds.append({"start": start, "end": previous or start})
            start = None
        previous = day
    if start is not None and dates:
        holds.append({"start": start, "end": dates[-1]})
    return holds


def _signal_times(market_id: str, index_dates: list[str], leader_dates: list[str]) -> list[datetime]:
    zone, _, close_clock = _clock(market_id)
    if market_id not in SPX_FOLLOWER_IDS or not leader_dates:
        return [_stamp(zone, day, close_clock) for day in index_dates]
    sources = _leader_source_indexes(index_dates, leader_dates)
    out: list[datetime] = []
    for day, src in zip(index_dates, sources):
        if src is None:
            out.append(_stamp(zone, day, close_clock))
        else:
            out.append(_stamp(_NY, leader_dates[src], _US_CLOSE))
    return out


def compute_b_v_link(
    market_id: str,
    bars: pd.DataFrame,
    pv: dict[str, Any],
    brk: pd.DataFrame,
    *,
    leader_dates: list[str] | None = None,
    fee_bps: float = FEE_BPS,
    fill_delay_bars: int = 0,
) -> dict[str, Any]:
    """Full-history book. Non-members and empty inputs return an empty book."""
    if market_id not in B_V_LINK_IDS or bars.empty or not pv.get("dates"):
        return empty_b_v_link()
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
    positions = list((pv.get("long") or {}).get("positions") or [])
    if len(positions) != len(dates):
        return empty_b_v_link()
    daily = pv.get("daily") or {}
    narratives = list(daily.get("narrative") or ["none"] * len(dates))
    long_ops = list(daily.get("long_op") or ["none"] * len(dates))
    warmup = list(pv.get("warmup") or [True] * len(dates))
    # During P_V_LINK warmup the long book is flat; stay cash (do not rotate into BRK).
    targets = [
        "cash" if (i < len(warmup) and warmup[i]) else pos
        for i, pos in enumerate(positions)
    ]
    delay = max(0, int(fill_delay_bars))
    if delay:
        targets = ["cash"] * delay + targets[:-delay]
    brk_dates: list[str] = []
    brk_opens: list[Any] = []
    brk_closes: list[Any] = []
    if brk is not None and not brk.empty:
        frame = brk.copy()
        frame["date"] = pd.to_datetime(frame["date"]).dt.strftime("%Y-%m-%d")
        frame = frame.sort_values("date")
        brk_dates = frame["date"].tolist()
        brk_opens = frame["open"].tolist() if "open" in frame.columns else frame["close"].tolist()
        brk_closes = frame["close"].tolist()
    sim = simulate_legs(
        market_id=market_id,
        index_dates=dates,
        index_opens=opens,
        index_closes=closes,
        signal_times=_signal_times(market_id, dates, leader_dates or []),
        targets=targets,
        narratives=narratives,
        brk_dates=brk_dates,
        brk_opens=brk_opens,
        brk_closes=brk_closes,
        fee_bps=fee_bps,
    )
    markers = list((pv.get("long") or {}).get("markers") or [])
    sleeve = sim["sleeve"]
    brk_by_day = {day: _num(px) for day, px in zip(brk_dates, brk_closes)}
    brk_close = [brk_by_day.get(day) for day in dates]
    return {
        "dates": dates,
        "markers": markers,
        "holds": _index_holds(dates, sleeve),
        "position": "long" if sleeve and sleeve[-1] == "index" else "flat",
        "cell": long_ops[-1] if long_ops else "none",
        "warmup": bool(warmup[-1]) if warmup else True,
        "equity": sim["equity"],
        "sleeve": sleeve,
        "trades": sim["trades"],
        "long_op": long_ops,
        "warmup_flags": warmup,
        "brk_close": brk_close,
    }


def slice_b_v_link(full: dict[str, Any], dates: list[str]) -> dict[str, Any]:
    """Crop a full book onto chart dates. Missing source dates keep the prior sleeve."""
    if not dates or not full.get("dates"):
        return empty_b_v_link()
    lookup = {day: i for i, day in enumerate(full["dates"])}
    equity: list[float] = []
    sleeve: list[str] = []
    brk_close: list[Any] = []
    last_equity = 1.0
    last_sleeve = "cash"
    last_brk = None
    src_brk = full.get("brk_close") or []
    for day in dates:
        idx = lookup.get(day)
        if idx is not None:
            last_equity = float(full["equity"][idx])
            last_sleeve = str(full["sleeve"][idx])
            if idx < len(src_brk):
                last_brk = src_brk[idx]
        equity.append(last_equity)
        sleeve.append(last_sleeve)
        brk_close.append(last_brk)
    date_set = set(dates)
    lo, hi = dates[0], dates[-1]
    markers = [dict(item) for item in full.get("markers") or [] if item.get("date") in date_set]
    holds: list[dict[str, str]] = []
    for block in full.get("holds") or []:
        start, end = max(str(block["start"]), lo), min(str(block["end"]), hi)
        if start <= end:
            holds.append({"start": start, "end": end})
    trades = [
        dict(item)
        for item in full.get("trades") or []
        if lo <= str(item.get("date")) <= hi
    ]
    end_idx = lookup.get(hi)
    long_ops = full.get("long_op") or []
    flags = full.get("warmup_flags") or []
    if end_idx is None:
        position, cell, warming = "flat", "none", True
    else:
        position = "long" if full["sleeve"][end_idx] == "index" else "flat"
        cell = long_ops[end_idx] if end_idx < len(long_ops) else "none"
        warming = bool(flags[end_idx]) if end_idx < len(flags) else True
    return {
        "markers": markers,
        "holds": holds,
        "position": position,
        "cell": cell,
        "warmup": warming,
        "equity": equity,
        "sleeve": sleeve,
        "trades": trades,
        "brk_close": brk_close,
    }


def load_leader_dates(data_dir: Path) -> list[str]:
    from storage.parquet_store import read_bars

    bars = read_bars(SPX_LEADER_ID, data_dir)
    if bars.empty:
        return []
    return pd.to_datetime(bars["date"]).dt.strftime("%Y-%m-%d").tolist()
