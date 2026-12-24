"""P_V_LINK：因果 Donchian 价格状态 + 标准 ATR/TR 脉冲 + L 分位 → 三本账。"""

from __future__ import annotations

import bisect
from typing import Any

import numpy as np
import pandas as pd

from config import Settings

NARRATIVES = (
    "bottom",
    "top",
    "short_slaughter",
    "up_stable",
    "coil_build",
    "dull_knife",
    "none",
)
OPS = ("open", "flat", "stop", "hold", "none")
NARRATIVE_OPS: dict[str, tuple[str, str]] = {
    "bottom": ("flat", "open"),
    "top": ("open", "flat"),
    "short_slaughter": ("stop", "hold"),
    "up_stable": ("stop", "open"),
    "coil_build": ("open", "flat"),
    "dull_knife": ("open", "stop"),
    "none": ("none", "none"),
}
BOOKS = ("short", "long", "ls")
SPX_LEADER_ID = "us_spx_vix"
# follower → leader：买卖信号跟 leader；本地价格、波动率、分位和唐奇安仍用本市场。
SIGNAL_FOLLOW_LEADER: dict[str, str] = {
    "us_dji_vxd": SPX_LEADER_ID,
    "us_ndx_vxn": SPX_LEADER_ID,
    "us_rut_rvx": SPX_LEADER_ID,
    "us_efa_vxefa": SPX_LEADER_ID,
    "jp_n225_jniv": SPX_LEADER_ID,
    "us_yinn_vhscei": "hk_hscei_vhscei",
    "us_upro_vix": SPX_LEADER_ID,
    "us_tqqq_vix": SPX_LEADER_ID,
    "us_mstr_bitvx": "us_ibit_bitvx",
}
SPX_FOLLOWER_IDS = frozenset(
    mid for mid, lid in SIGNAL_FOLLOW_LEADER.items() if lid == SPX_LEADER_ID
)
STICKY_ATR_MULT = 2
# 脉冲 ATR 倍数：一级 / 二级 / 三级（嵌套：更高等级成立时更低等级亦成立）
PULSE_ATR_MULT = (1.0, 1.5, 2.0)
# top：近 N 日 close 涨幅相对 ATR[t-lag] 的门槛（不进 settings）
TOP_MOVE_DAYS = 5
TOP_MOVE_ATR_LAG = 2
TOP_MOVE_ATR_MULT = 5.0
DAILY_KEYS = (
    "cell",
    "narrative",
    "short_op",
    "long_op",
    "price_state",
    "price_state_days",
    "vol_state",
    "price_coil",
    "price_move_5d_atr",
    "price_move_5d_ok",
    "price_atr_up",
    "vol_atr_up",
    "price_atr_down",
    "vol_atr_down",
    "price_atr_up_l2",
    "vol_atr_up_l2",
    "price_atr_down_l2",
    "vol_atr_down_l2",
    "price_atr_up_l3",
    "vol_atr_up_l3",
    "price_atr_down_l3",
    "vol_atr_down_l3",
    "l1_pct",
    "l3_pct",
    "l_pct",
    "w_pct",
    "price_abs_diff",
    "price_diff",
    "price_tr",
    "price_true_atr",
    "vol_abs_diff",
    "vol_diff",
    "vol_tr",
    "vol_true_atr",
    "donchian_upper",
    "donchian_lower",
)


def _nullable_bools(series: pd.Series) -> list[bool | None]:
    return [None if pd.isna(v) else bool(v) for v in series]


def _nullable_floats(series: pd.Series) -> list[float | None]:
    return [None if pd.isna(v) else float(v) for v in series]


def _empty_daily() -> dict[str, list]:
    return {k: [] for k in DAILY_KEYS}


def true_range(high: pd.Series, low: pd.Series, close: pd.Series) -> pd.Series:
    """TR_t = H-L（无昨收）或 max(H-L, |H-昨收|, |L-昨收|)。"""
    prev = close.shift(1)
    hl = (high - low).abs()
    tr = pd.concat([hl, (high - prev).abs(), (low - prev).abs()], axis=1).max(axis=1)
    return tr.where(prev.notna(), hl)


def true_atr(high: pd.Series, low: pd.Series, close: pd.Series, n: int) -> pd.Series:
    """标准 ATR：TR 的 n 日均值，窗口止于 t-1。"""
    return true_range(high, low, close).shift(1).rolling(n, min_periods=n).mean()


def donchian_upper_lower(
    high: pd.Series, low: pd.Series, n: int
) -> tuple[pd.Series, pd.Series]:
    """上沿/下沿只用 [t-n, t-1]。"""
    upper = high.shift(1).rolling(n, min_periods=n).max()
    lower = low.shift(1).rolling(n, min_periods=n).min()
    return upper, lower


def _tr_pulse_pair(
    tr: pd.Series, atr: pd.Series, diff: pd.Series, k: float
) -> tuple[pd.Series, pd.Series]:
    """标准账：TR > k·ATR 且 Δ 有方向。"""
    ok = atr.notna() & tr.notna() & diff.notna()
    thr = k * atr
    return ((tr > thr) & (diff > 0)).where(ok), ((tr > thr) & (diff < 0)).where(ok)


def _trailing_percentile(series: pd.Series, years: int, min_samples: int) -> pd.Series:
    dates = pd.to_datetime(series.index)
    vals = series.to_numpy(dtype=float, copy=False)
    out = np.full(len(series), np.nan)
    for i in range(len(series)):
        v = vals[i]
        if not np.isfinite(v):
            continue
        cutoff = dates[i] - pd.DateOffset(years=years)
        sl = vals[: i + 1]
        ds = dates[: i + 1]
        window = sl[(ds >= cutoff) & np.isfinite(sl)]
        if len(window) < min_samples:
            continue
        out[i] = float((window <= v).sum() / len(window) * 100.0)
    return pd.Series(out, index=series.index)


def _sticky_states(
    close: pd.Series,
    upper: pd.Series,
    lower: pd.Series,
    atr: pd.Series,
    *,
    high: pd.Series | None = None,
    low: pd.Series | None = None,
) -> list[str | None]:
    """Donchian 内外状态带粘性。

    收盘在通道外立刻记 up/down。回到通道内时，要连续两根刺破沿内
    ``STICKY_ATR_MULT``·ATR 带才改回 range。通道无效的日子返回 None，
    且不重置计数和上一状态。
    """
    hi = high if high is not None else close
    lo_bar = low if low is not None else close
    prev = "range"
    up_n = 0
    down_n = 0
    states: list[str | None] = []
    for i in range(len(close)):
        c = close.iloc[i]
        u = upper.iloc[i]
        lo = lower.iloc[i]
        if pd.isna(c) or pd.isna(u) or pd.isna(lo) or float(u) < float(lo):
            states.append(None)
            continue
        cf, uf, lf = float(c), float(u), float(lo)
        a = atr.iloc[i]
        a_ok = not pd.isna(a)
        if cf > uf:
            if prev != "up":
                up_n = 0
            down_n = 0
            cur = "up"
        elif cf < lf:
            if prev != "down":
                down_n = 0
            up_n = 0
            cur = "down"
        elif prev == "up":
            if a_ok:
                band = uf - STICKY_ATR_MULT * float(a)
                px_ok = not pd.isna(lo_bar.iloc[i])
                px = float(lo_bar.iloc[i]) if px_ok else None
                if px_ok and px is not None and px < band:
                    up_n += 1
            if up_n >= 2:
                cur = "range"
                up_n = 0
                down_n = 0
            else:
                cur = "up"
        elif prev == "down":
            if a_ok:
                band = lf + STICKY_ATR_MULT * float(a)
                px_ok = not pd.isna(hi.iloc[i])
                px = float(hi.iloc[i]) if px_ok else None
                if px_ok and px is not None and px > band:
                    down_n += 1
            if down_n >= 2:
                cur = "range"
                up_n = 0
                down_n = 0
            else:
                cur = "down"
        else:
            cur = "range"
            up_n = 0
            down_n = 0
        states.append(cur)
        prev = cur
    return states


def _l_side_ok(val) -> bool:
    return not pd.isna(val)


def _cmp(val, op) -> bool:
    if pd.isna(val):
        return False
    return op(float(val))


def _or_l(l1, l3, pred1: bool, pred3: bool) -> bool:
    """Q2=C: at least one side valid; valid sides OR; both missing → False."""
    ok1, ok3 = _l_side_ok(l1), _l_side_ok(l3)
    if not ok1 and not ok3:
        return False
    return (ok1 and pred1) or (ok3 and pred3)


def _ops_for(narrative: str) -> tuple[str, str]:
    return NARRATIVE_OPS[narrative]


def _armed_ops(
    narrative: str, *, break_upper: bool, break_lower: bool
) -> tuple[str, str]:
    """动作表 + 稳定/钝刀破沿门闩：未武装 → hold/hold。"""
    if narrative == "up_stable" and not break_upper:
        return ("hold", "hold")
    if narrative == "dull_knife" and not break_lower:
        return ("hold", "hold")
    return _ops_for(narrative)


def _break_upper_lower(
    close: pd.Series, upper: pd.Series, lower: pd.Series
) -> tuple[list[bool], list[bool]]:
    """当日 close 相对因果 Donchian：破上沿 / 破下沿；缺数 → False。"""
    bu: list[bool] = []
    bl: list[bool] = []
    for i in range(len(close)):
        c = close.iloc[i]
        u = upper.iloc[i]
        lo = lower.iloc[i]
        if pd.isna(c) or pd.isna(u) or pd.isna(lo):
            bu.append(False)
            bl.append(False)
            continue
        cf, uf, lf = float(c), float(u), float(lo)
        bu.append(cf > uf)
        bl.append(cf < lf)
    return bu, bl


def _bool_at(series: pd.Series, i: int) -> bool:
    value = series.iloc[i]
    return False if pd.isna(value) else bool(value)


def _pulse_up_max(level1: bool, level2: bool, level3: bool) -> int:
    if level3:
        return 3
    if level2:
        return 2
    if level1:
        return 1
    return 0


def _price_up_at_least(
    price_atr_up: pd.Series,
    price_atr_up_l2: pd.Series,
    price_atr_up_l3: pd.Series,
    i: int,
    level: int,
) -> bool:
    """嵌套脉冲：level 1 ← L1|L2|L3；level 2 ← L2|L3。"""
    return (
        _pulse_up_max(
            _bool_at(price_atr_up, i),
            _bool_at(price_atr_up_l2, i),
            _bool_at(price_atr_up_l3, i),
        )
        >= level
    )


def _price_state_days(price_state: list[str | None]) -> list[int | None]:
    """Consecutive same price_state length ending at each bar; None state → null."""
    out: list[int | None] = []
    run = 0
    prev: str | None = None
    for ps in price_state:
        if ps is None:
            run = 0
            prev = None
            out.append(None)
        elif ps == prev:
            run += 1
            out.append(run)
        else:
            run = 1
            prev = ps
            out.append(run)
    return out


def _price_move_5d(
    close: pd.Series,
    atr: pd.Series,
    *,
    days: int = TOP_MOVE_DAYS,
    atr_lag: int = TOP_MOVE_ATR_LAG,
    mult: float = TOP_MOVE_ATR_MULT,
) -> tuple[list[float | None], list[bool | None]]:
    """(close[t]-close[t-days])/ATR[t-atr_lag]; ok is True iff ratio > mult; else nulls."""
    ratios: list[float | None] = []
    oks: list[bool | None] = []
    n = len(close)
    for i in range(n):
        j = i - atr_lag
        if i < days or j < 0:
            ratios.append(None)
            oks.append(None)
            continue
        c0 = close.iloc[i - days]
        c1 = close.iloc[i]
        a = atr.iloc[j]
        if pd.isna(c0) or pd.isna(c1) or pd.isna(a) or float(a) <= 0:
            ratios.append(None)
            oks.append(None)
            continue
        ratio = (float(c1) - float(c0)) / float(a)
        ratios.append(ratio)
        oks.append(ratio > mult)
    return ratios, oks


def _classify_narratives(
    price_state: list[str | None],
    vol_state: list[str | None],
    width_pct: pd.Series,
    l1_pct: pd.Series,
    l3_pct: pd.Series,
    price_atr_up: pd.Series,
    price_atr_up_l2: pd.Series,
    price_atr_up_l3: pd.Series,
    vol_atr_up: pd.Series,
    vol_atr_up_l2: pd.Series,
    vol_atr_up_l3: pd.Series,
    price_atr_down: pd.Series,
    price_move_5d_ok: list[bool | None],
    price_move_5d_atr: list[float | None],
    st,
) -> list[str]:
    narratives: list[str] = []
    state_days = _price_state_days(price_state)
    for i, ps in enumerate(price_state):
        vs = vol_state[i]
        days = state_days[i]
        l1 = l1_pct.iloc[i]
        l3 = l3_pct.iloc[i]
        w = width_pct.iloc[i]
        pau = _bool_at(price_atr_up, i)
        pau_l2 = _bool_at(price_atr_up_l2, i)
        pau_l3 = _bool_at(price_atr_up_l3, i)
        vau = _bool_at(vol_atr_up, i)
        vau_l2 = _bool_at(vol_atr_up_l2, i)
        vau_l3 = _bool_at(vol_atr_up_l3, i)
        pad = _bool_at(price_atr_down, i)
        move_ok = price_move_5d_ok[i] is True
        ratio = price_move_5d_atr[i]
        move_down_ok = (
            ratio is not None
            and not pd.isna(ratio)
            and float(ratio) < -int(st.bottom_move_atr_mult)
        )
        price_up_max = _pulse_up_max(pau, pau_l2, pau_l3)
        vol_up_max = _pulse_up_max(vau, vau_l2, vau_l3)
        l_bottom = _or_l(
            l1,
            l3,
            _cmp(l1, lambda x: x >= st.l1_climax),
            _cmp(l3, lambda x: x >= st.l3_climax),
        )
        l_coil = _or_l(
            l1,
            l3,
            _cmp(l1, lambda x: x <= st.l1_build_max),
            _cmp(l3, lambda x: x <= st.l3_build_max),
        )
        l_dull = _or_l(
            l1,
            l3,
            _cmp(l1, lambda x: x <= st.l1_hold_max),
            _cmp(l3, lambda x: x <= st.l3_hold_max),
        )
        l_up_stable = _or_l(
            l1,
            l3,
            _cmp(l1, lambda x: x <= st.l1_stable_max),
            _cmp(l3, lambda x: x <= st.l3_stable_max),
        )
        l_stop_suppress = _or_l(
            l1,
            l3,
            _cmp(l1, lambda x: x <= st.l1_stop_suppress_max),
            _cmp(l3, lambda x: x <= st.l3_stop_suppress_max),
        )
        w_ok = not pd.isna(w)
        coil = ps == "range" and (not w_ok or float(w) <= st.width_pct_max)
        trend_ok = days is not None and days >= st.min_trend_days
        bottom = (
            ps == "down"
            and (trend_ok or move_down_ok)
            and pad
            and vau
            and l_bottom
        )
        if i >= 2:
            l1_days = sum(
                1
                for j in (i - 2, i - 1, i)
                if _price_up_at_least(
                    price_atr_up, price_atr_up_l2, price_atr_up_l3, j, 1
                )
            )
            l2_in_window = any(
                _price_up_at_least(
                    price_atr_up, price_atr_up_l2, price_atr_up_l3, j, 2
                )
                for j in (i - 2, i - 1, i)
            )
            t_has_l1 = _price_up_at_least(
                price_atr_up, price_atr_up_l2, price_atr_up_l3, i, 1
            )
        else:
            l1_days = 0
            l2_in_window = False
            t_has_l1 = False
        top = (
            ps == "up"
            and trend_ok
            and move_ok
            and i >= 2
            and t_has_l1
            and l1_days >= 2
            and l2_in_window
        )
        slaughter = (
            ps in ("up", "down")
            and price_up_max >= 1
            and vol_up_max >= 1
            and not (price_up_max == 1 and vol_up_max == 1)
            and not l_stop_suppress
        )
        up_stable = (
            ps == "up"
            and l_up_stable
            and vs in ("range", "down")
        )
        coil_build = coil and (not pau) and (not pad) and vau and l_coil
        dull_knife = ps == "down" and l_dull and vs in ("range", "up")

        if bottom:
            narrative = "bottom"
        elif top:
            narrative = "top"
        elif slaughter:
            narrative = "short_slaughter"
        elif up_stable:
            narrative = "up_stable"
        elif coil_build:
            narrative = "coil_build"
        elif dull_knife:
            narrative = "dull_knife"
        else:
            narrative = "none"
        narratives.append(narrative)
    return narratives


def _transition(
    old: str,
    narrative: str,
    book: str,
    *,
    reverse_slaughter: bool = False,
    reverse_up_stable: bool = False,
    reverse_dull: bool = False,
    break_upper: bool = False,
    break_lower: bool = False,
) -> tuple[str, dict[str, str] | None]:
    """单日本账迁移，返回新仓位，以及仅在开平仓时才有的 marker。

    ``short`` / ``long`` 只看本侧已武装动作；``ls`` 才按叙事切换。
    ``up_stable`` / ``dull_knife`` 在对应破沿标志为假时保持原仓。
    ``reverse_*`` 为真时，平仓改成反向开仓。
    """
    if book not in BOOKS:
        raise ValueError(f"unknown book: {book!r}")
    short_op, long_op = _armed_ops(
        narrative, break_upper=break_upper, break_lower=break_lower
    )

    def marker(side: str, kind: str) -> dict[str, str]:
        return {
            "side": side,
            "kind": kind,
            "narrative": narrative,
            "short_op": short_op,
            "long_op": long_op,
            "cell": short_op,
        }

    if book == "short":
        if old == "flat" and short_op == "open":
            return "short", marker("sell", "open")
        if old == "short" and short_op in {"flat", "stop"}:
            return "flat", marker("buy", "close")
        if old == "short":
            return "short", None
        return "flat", None
    if book == "long":
        if old == "flat" and long_op == "open":
            return "long", marker("buy", "open")
        if old == "long" and long_op in {"flat", "stop"}:
            return "flat", marker("sell", "close")
        if old == "long":
            return "long", None
        return "flat", None

    if narrative == "bottom":
        if old == "short":
            return "long", marker("buy", "reverse")
        if old == "flat":
            return "long", marker("buy", "open")
        return "long", None
    if narrative in {"top", "coil_build"}:
        if old == "long":
            return "short", marker("sell", "reverse")
        if old == "flat":
            return "short", marker("sell", "open")
        return "short", None
    if narrative == "short_slaughter":
        if old == "short":
            if reverse_slaughter:
                return "long", marker("buy", "reverse")
            return "flat", marker("buy", "close")
        return old, None
    if narrative == "up_stable":
        if not break_upper:
            return old, None
        if old == "short":
            if reverse_up_stable:
                return "long", marker("buy", "reverse")
            return "flat", marker("buy", "close")
        if old == "flat":
            return "long", marker("buy", "open")
        return "long", None
    if narrative == "dull_knife":
        if not break_lower:
            return old, None
        if old == "long":
            if reverse_dull:
                return "short", marker("sell", "reverse")
            return "flat", marker("sell", "close")
        if old == "flat":
            return "short", marker("sell", "open")
        return "short", None
    return old, None


def _holds_from_positions(dates: list[str], positions: list[str]) -> list[dict[str, str]]:
    holds: list[dict[str, str]] = []
    start: str | None = None
    for i, p in enumerate(positions):
        in_pos = p != "flat"
        if in_pos and start is None:
            start = dates[i]
        elif not in_pos and start is not None:
            holds.append({"start": start, "end": dates[i - 1]})
            start = None
    if start is not None:
        holds.append({"start": start, "end": dates[-1]})
    return holds


def _run_book(
    narratives: list[str],
    dates: list[str],
    valid: list[bool],
    warmup_bars: int,
    book: str,
    st,
    *,
    break_upper: list[bool],
    break_lower: list[bool],
) -> dict[str, Any]:
    """按日推进一本账。预热按有效 bar（价和波动率都有）计数；预热期内仓位保持 flat、不打点。"""
    pos = "flat"
    positions: list[str] = []
    markers: list[dict[str, str]] = []
    valid_n = 0
    for i, narrative in enumerate(narratives):
        if valid[i]:
            valid_n += 1
        warming = valid_n <= warmup_bars
        if warming:
            pos = "flat"
            positions.append(pos)
            continue
        new, marker = _transition(
            pos,
            narrative,
            book,
            reverse_slaughter=st.ls_reverse_short_slaughter,
            reverse_up_stable=st.ls_reverse_up_stable,
            reverse_dull=st.ls_reverse_dull_knife,
            break_upper=break_upper[i],
            break_lower=break_lower[i],
        )
        pos = new
        positions.append(pos)
        if marker:
            markers.append({"date": dates[i], "narrative": narratives[i], **marker})
    return {
        "markers": markers,
        "holds": _holds_from_positions(dates, positions),
        "positions": positions,
    }


def compute_p_v_link(bars: pd.DataFrame, settings: Settings) -> dict[str, Any]:
    """对整段 bars 做因果计算，不按图表窗口裁切。

    缺 high/low 时用 close 填充。返回 ``dates``、``daily`` 以及 ``BOOKS``
    三本账；``cells`` 与 ``daily["short_op"]`` 相同。
    """
    st = settings.p_v_link
    df = bars.copy()
    df["date"] = pd.to_datetime(df["date"]).dt.normalize()
    df = df.sort_values("date").reset_index(drop=True)
    close = df["underlying_close"].astype(float)
    vol = df["vol_close"].astype(float)
    high = df["underlying_high"].astype(float) if "underlying_high" in df.columns else close
    low = df["underlying_low"].astype(float) if "underlying_low" in df.columns else close
    high = high.fillna(close)
    low = low.fillna(close)
    v_high = df["vol_high"].astype(float) if "vol_high" in df.columns else vol
    v_low = df["vol_low"].astype(float) if "vol_low" in df.columns else vol
    v_high = v_high.fillna(vol)
    v_low = v_low.fillna(vol)

    upper, lower = donchian_upper_lower(high, low, st.donchian_n)
    mid = (upper + lower) / 2.0
    width = (upper - lower) / mid.replace(0, np.nan)
    width = width.where(mid > 0)
    idx = pd.DatetimeIndex(df["date"])
    width.index = idx
    vol_s = vol.copy()
    vol_s.index = idx
    width_pct = _trailing_percentile(width, st.percentile_years, st.min_percentile_samples)
    l3_pct = _trailing_percentile(vol_s, st.percentile_years, st.min_percentile_samples)
    l1_pct = _trailing_percentile(vol_s, st.percentile_years_l1, st.min_percentile_samples_l1)

    p_diff = close.diff()
    v_diff = vol.diff()
    p_abs = p_diff.abs()
    v_abs = v_diff.abs()
    p_tr_all = true_range(high, low, close)
    v_tr_all = true_range(v_high, v_low, vol)
    p_true_atr = true_atr(high, low, close, st.atr_n)
    v_true_atr = true_atr(v_high, v_low, vol, st.atr_n)
    k1, k2, k3 = PULSE_ATR_MULT
    price_atr_up, price_atr_down = _tr_pulse_pair(p_tr_all, p_true_atr, p_diff, k1)
    vol_atr_up, vol_atr_down = _tr_pulse_pair(v_tr_all, v_true_atr, v_diff, k1)
    price_atr_up_l2, price_atr_down_l2 = _tr_pulse_pair(
        p_tr_all, p_true_atr, p_diff, k2
    )
    vol_atr_up_l2, vol_atr_down_l2 = _tr_pulse_pair(
        v_tr_all, v_true_atr, v_diff, k2
    )
    price_atr_up_l3, price_atr_down_l3 = _tr_pulse_pair(
        p_tr_all, p_true_atr, p_diff, k3
    )
    vol_atr_up_l3, vol_atr_down_l3 = _tr_pulse_pair(
        v_tr_all, v_true_atr, v_diff, k3
    )

    price_state = _sticky_states(
        close,
        upper,
        lower,
        p_true_atr,
        high=high,
        low=low,
    )
    v_upper, v_lower = donchian_upper_lower(v_high, v_low, st.donchian_n)
    vol_state = _sticky_states(
        vol,
        v_upper,
        v_lower,
        v_true_atr,
        high=v_high,
        low=v_low,
    )
    price_move_5d_atr, price_move_5d_ok = _price_move_5d(close, p_true_atr)
    narratives = _classify_narratives(
        price_state,
        vol_state,
        width_pct,
        l1_pct,
        l3_pct,
        price_atr_up,
        price_atr_up_l2,
        price_atr_up_l3,
        vol_atr_up,
        vol_atr_up_l2,
        vol_atr_up_l3,
        price_atr_down,
        price_move_5d_ok,
        price_move_5d_atr,
        st,
    )
    price_state_days = _price_state_days(price_state)
    break_upper, break_lower = _break_upper_lower(close, upper, lower)
    ops = [
        _armed_ops(n, break_upper=bu, break_lower=bl)
        for n, bu, bl in zip(narratives, break_upper, break_lower)
    ]
    short_ops = [short_op for short_op, _ in ops]
    long_ops = [long_op for _, long_op in ops]
    dates = [d.strftime("%Y-%m-%d") for d in df["date"]]
    valid = (close.notna() & vol.notna()).tolist()
    warmup = [False] * len(dates)
    vn = 0
    for i, ok in enumerate(valid):
        if ok:
            vn += 1
        warmup[i] = vn <= st.warmup_bars

    price_coil: list[bool | None] = []
    for i, ps in enumerate(price_state):
        w = width_pct.iloc[i]
        if ps is None:
            price_coil.append(None)
        else:
            w_ok = not pd.isna(w)
            price_coil.append(ps == "range" and (not w_ok or float(w) <= st.width_pct_max))

    out: dict[str, Any] = {
        "dates": dates,
        "cells": short_ops,
        "warmup": warmup,
        "daily": {
            "cell": short_ops,
            "narrative": narratives,
            "short_op": short_ops,
            "long_op": long_ops,
            "price_state": price_state,
            "price_state_days": price_state_days,
            "vol_state": vol_state,
            "price_coil": price_coil,
            "price_move_5d_atr": price_move_5d_atr,
            "price_move_5d_ok": price_move_5d_ok,
            "price_atr_up": _nullable_bools(price_atr_up),
            "vol_atr_up": _nullable_bools(vol_atr_up),
            "price_atr_down": _nullable_bools(price_atr_down),
            "vol_atr_down": _nullable_bools(vol_atr_down),
            "price_atr_up_l2": _nullable_bools(price_atr_up_l2),
            "vol_atr_up_l2": _nullable_bools(vol_atr_up_l2),
            "price_atr_down_l2": _nullable_bools(price_atr_down_l2),
            "vol_atr_down_l2": _nullable_bools(vol_atr_down_l2),
            "price_atr_up_l3": _nullable_bools(price_atr_up_l3),
            "vol_atr_up_l3": _nullable_bools(vol_atr_up_l3),
            "price_atr_down_l3": _nullable_bools(price_atr_down_l3),
            "vol_atr_down_l3": _nullable_bools(vol_atr_down_l3),
            "l1_pct": _nullable_floats(l1_pct),
            "l3_pct": _nullable_floats(l3_pct),
            "l_pct": _nullable_floats(l3_pct),
            "w_pct": _nullable_floats(width_pct),
            "price_abs_diff": _nullable_floats(p_abs),
            "price_diff": _nullable_floats(p_diff),
            "price_tr": _nullable_floats(p_tr_all),
            "price_true_atr": _nullable_floats(p_true_atr),
            "vol_abs_diff": _nullable_floats(v_abs),
            "vol_diff": _nullable_floats(v_diff),
            "vol_tr": _nullable_floats(v_tr_all),
            "vol_true_atr": _nullable_floats(v_true_atr),
            "donchian_upper": _nullable_floats(upper),
            "donchian_lower": _nullable_floats(lower),
        },
    }
    for book in BOOKS:
        ran = _run_book(
            narratives,
            dates,
            valid,
            st.warmup_bars,
            book,
            st,
            break_upper=break_upper,
            break_lower=break_lower,
        )
        out[book] = {
            "markers": ran["markers"],
            "holds": ran["holds"],
            "positions": ran["positions"],
        }
    return out


def _leader_source_indexes(follower_dates: list[str], leader_dates: list[str]) -> list[int | None]:
    """Bar i stores the leader signal that the next follower open will trade.

    That signal is the latest leader close strictly before ``follower_dates[i + 1]``.
    The last bar has no next open, so it keeps the latest leader close on or before itself.
    """
    sources: list[int | None] = []
    last = len(follower_dates) - 1
    for i, day in enumerate(follower_dates):
        cutoff = follower_dates[i + 1] if i < last else None
        if cutoff is None:
            j = bisect.bisect_right(leader_dates, day) - 1
        else:
            j = bisect.bisect_left(leader_dates, cutoff) - 1
        sources.append(j if j >= 0 else None)
    return sources


def _marker_for_position_change(
    old: str,
    new: str,
    *,
    narrative: str,
    short_op: str,
    long_op: str,
) -> dict[str, str] | None:
    if old == new:
        return None
    change = {
        ("flat", "long"): ("buy", "open"),
        ("long", "flat"): ("sell", "close"),
        ("flat", "short"): ("sell", "open"),
        ("short", "flat"): ("buy", "close"),
        ("short", "long"): ("buy", "reverse"),
        ("long", "short"): ("sell", "reverse"),
    }.get((old, new))
    if change is None:
        return None
    side, kind = change
    return {
        "side": side,
        "kind": kind,
        "narrative": narrative,
        "short_op": short_op,
        "long_op": long_op,
        "cell": short_op,
    }


def follow_leader_signal(local: dict[str, Any], leader: dict[str, Any]) -> dict[str, Any]:
    """Replace narrative and the three books with the leader's, aligned for next open.

    Local price, volume, percentile and Donchian fields stay on ``local``.
    """
    sources = _leader_source_indexes(local["dates"], leader["dates"])
    leader_daily = leader["daily"]
    narratives: list[str] = []
    short_ops: list[str] = []
    long_ops: list[str] = []
    for src in sources:
        if src is None:
            narratives.append("none")
            short_ops.append("none")
            long_ops.append("none")
            continue
        narratives.append(leader_daily["narrative"][src])
        short_ops.append(leader_daily["short_op"][src])
        long_ops.append(leader_daily["long_op"][src])
    local["cells"] = short_ops
    daily = local["daily"]
    daily["narrative"] = narratives
    daily["short_op"] = short_ops
    daily["long_op"] = long_ops
    daily["cell"] = short_ops
    for book in BOOKS:
        leader_pos = leader[book]["positions"]
        positions = ["flat" if src is None else leader_pos[src] for src in sources]
        markers: list[dict[str, str]] = []
        prev = "flat"
        for i, pos in enumerate(positions):
            marker = _marker_for_position_change(
                prev,
                pos,
                narrative=narratives[i],
                short_op=short_ops[i],
                long_op=long_ops[i],
            )
            if marker is not None:
                markers.append({"date": local["dates"][i], **marker})
            prev = pos
        local[book] = {
            "positions": positions,
            "markers": markers,
            "holds": _holds_from_positions(local["dates"], positions),
        }
    return local


def _empty_book() -> dict[str, Any]:
    return {
        "markers": [],
        "holds": [],
        "position": "flat",
        "cell": "none",
        "warmup": True,
        "positions": [],
    }


def _slice_daily(full: dict[str, Any], dates: list[str]) -> dict[str, list]:
    src = full.get("daily") or {}
    lookup = {d: i for i, d in enumerate(full.get("dates") or [])}
    idxs = [lookup[d] for d in dates if d in lookup]
    out: dict[str, list] = {}
    for key in DAILY_KEYS:
        arr = src.get(key) or []
        out[key] = [arr[i] if i < len(arr) else None for i in idxs]
    return out


def slice_p_v_link(full: dict[str, Any], dates: list[str]) -> dict[str, Any]:
    """按给定日期裁切整段结果。``dates`` 须按时间升序。

    markers 必须落在日期集合内；holds 只要与 [首日, 末日] 重叠就截断保留。
    仓位、cell、warmup 取末日在 ``full`` 里的值；末日不在序列里则为 flat。
    """
    if not dates:
        empty = {k: _empty_book() for k in BOOKS}
        empty["daily"] = _empty_daily()
        empty["warmup"] = []
        return empty
    date_set = set(dates)
    lo, hi = dates[0], dates[-1]
    lookup = {d: i for i, d in enumerate(full["dates"])}

    def one(book: dict[str, Any]) -> dict[str, Any]:
        markers = [m for m in book["markers"] if m["date"] in date_set]
        holds: list[dict[str, str]] = []
        for h in book["holds"]:
            a, b = max(h["start"], lo), min(h["end"], hi)
            if a <= b:
                holds.append({"start": a, "end": b})
        positions = [
            book["positions"][lookup[d]] if d in lookup else "flat" for d in dates
        ]
        idx = lookup.get(hi)
        if idx is None:
            sliced: dict[str, Any] = {
                "markers": markers,
                "holds": holds,
                "position": "flat",
                "cell": "none",
                "warmup": True,
                "positions": positions,
            }
        else:
            sliced = {
                "markers": markers,
                "holds": holds,
                "position": book["positions"][idx],
                "cell": full["cells"][idx],
                "warmup": bool(full["warmup"][idx]),
                "positions": positions,
            }
        if book.get("equity"):
            src_eq = book["equity"]
            src_sl = book.get("sleeve") or []
            eq_out: list[float] = []
            sl_out: list[str] = []
            last_eq = 1.0
            last_sl = "cash"
            for d in dates:
                j = lookup.get(d)
                if j is not None and j < len(src_eq):
                    last_eq = float(src_eq[j])
                    if j < len(src_sl):
                        last_sl = str(src_sl[j])
                eq_out.append(last_eq)
                sl_out.append(last_sl)
            sliced["equity"] = eq_out
            sliced["sleeve"] = sl_out
            sliced["trades"] = [
                dict(row)
                for row in (book.get("trades") or [])
                if lo <= str(row.get("date") or "") <= hi
            ]
        if book.get("main_symbol"):
            sliced["main_symbol"] = book["main_symbol"]
        if book.get("inverse_symbol"):
            sliced["inverse_symbol"] = book["inverse_symbol"]
        return sliced

    out = {k: one(full[k]) for k in BOOKS}
    if full.get("main_symbol"):
        out["main_symbol"] = full["main_symbol"]
    if full.get("inverse_symbol"):
        out["inverse_symbol"] = full["inverse_symbol"]
    out["daily"] = _slice_daily(full, dates)
    warm = full.get("warmup") or []
    out["warmup"] = [
        bool(warm[lookup[d]]) if d in lookup and lookup[d] < len(warm) else True
        for d in dates
    ]
    return out
