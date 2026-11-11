from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from config import PROJECT_ROOT, load_settings, settings_for_market
from storage.parquet_store import read_bars
from strategy.p_v_link import (
    STICKY_ATR_MULT,
    TOP_MOVE_ATR_LAG,
    TOP_MOVE_ATR_MULT,
    TOP_MOVE_DAYS,
    _armed_ops,
    _classify_narratives,
    _ops_for,
    _price_move_5d,
    _price_state_days,
    _run_book,
    _sticky_states,
    _transition,
    compute_p_v_link,
    donchian_upper_lower,
    slice_p_v_link,
    true_atr,
    true_range,
)


def _s(**kwargs):
    base = load_settings()
    st = replace(
        base.p_v_link,
        warmup_bars=5,
        donchian_n=3,
        atr_n=3,
        min_percentile_samples=3,
        min_percentile_samples_l1=3,
        percentile_years=10,
    )
    if kwargs:
        st = replace(st, **kwargs)
    return replace(base, p_v_link=st)


def _bars(close, vol, high=None, low=None, vol_high=None, vol_low=None):
    n = len(close)
    df = pd.DataFrame(
        {
            "date": pd.date_range("2020-01-01", periods=n, freq="B"),
            "underlying_close": close,
            "vol_close": vol,
            "source": ["t"] * n,
        }
    )
    if high is not None:
        df["underlying_high"] = high
        df["underlying_low"] = low
    if vol_high is not None:
        df["vol_high"] = vol_high
        df["vol_low"] = vol_low
    return df


def _coil_close_vol(*, high_l: bool):
    close = []
    for i in range(12):
        close.append(80.0 if i % 2 == 0 else 120.0)
    close.extend([100.0] * 8)
    if high_l:
        vol = [15.0] * 19 + [25.0]
    else:
        vol = [40.0] * 5 + [15.0] * 14 + [25.0]
    return close, vol


def _series(vals):
    return pd.Series(vals, dtype=float)


def _classify(
    *,
    price_state,
    vol_state=None,
    width_pct=None,
    l1=None,
    l3=None,
    price_atr_up=None,
    price_atr_up_l2=None,
    price_atr_up_l3=None,
    vol_atr_up=None,
    vol_atr_up_l2=None,
    vol_atr_up_l3=None,
    price_atr_down=None,
    price_move_5d_ok=None,
    price_move_5d_atr=None,
    st=None,
):
    n = len(price_state)
    vals = lambda value, default: _series(default if value is None else value)
    move_ok = [True] * n if price_move_5d_ok is None else list(price_move_5d_ok)
    move_atr = [None] * n if price_move_5d_atr is None else list(price_move_5d_atr)
    return _classify_narratives(
        price_state,
        [None] * n if vol_state is None else vol_state,
        vals(width_pct, [50.0] * n),
        vals(l1, [50.0] * n),
        vals(l3, [50.0] * n),
        vals(price_atr_up, [False] * n),
        vals(price_atr_up_l2, [False] * n),
        vals(price_atr_up_l3, [False] * n),
        vals(vol_atr_up, [False] * n),
        vals(vol_atr_up_l2, [False] * n),
        vals(vol_atr_up_l3, [False] * n),
        vals(price_atr_down, [False] * n),
        move_ok,
        move_atr,
        (st or _s()).p_v_link,
    )


def test_price_state_days_run_length():
    assert _price_state_days(["up", "up", "down", None, "down", "down", "down"]) == [
        1,
        2,
        1,
        None,
        1,
        2,
        3,
    ]


def test_price_move_5d_ratio_and_ok():
    close = _series([100.0, 101.0, 102.0, 103.0, 104.0, 110.0])
    # ATR[t]=2 would give 5; gate uses ATR[t-2]=ATR[3]=1 → (110-100)/1 = 10
    atr = _series([9.0, 9.0, 9.0, 1.0, 4.0, 2.0])
    ratios, oks = _price_move_5d(close, atr, days=5, mult=5.0)
    assert ratios[:5] == [None, None, None, None, None]
    assert oks[:5] == [None, None, None, None, None]
    assert ratios[5] == pytest.approx(10.0)
    assert oks[5] is True
    # ATR[t] is valid; ATR[t-2] == 0 must not divide
    atr0 = _series([1.0, 1.0, 1.0, 0.0, 1.0, 1.0])
    ratios0, oks0 = _price_move_5d(close, atr0)
    assert ratios0[5] is None
    assert oks0[5] is None
    assert TOP_MOVE_DAYS == 5
    assert TOP_MOVE_ATR_LAG == 2
    assert TOP_MOVE_ATR_MULT == 5.0


def test_classify_bottom():
    st = _s().p_v_link
    n = 5
    narr = _classify_narratives(
        ["down"] * n,
        [None] * n,
        _series([50.0] * n),
        _series([95.0] * n),
        _series([50.0] * n),
        _series([False] * n),
        _series([False] * n),
        _series([False] * n),
        _series([False] * (n - 1) + [True]),
        _series([False] * n),
        _series([False] * n),
        _series([False] * (n - 1) + [True]),
        [True] * n,
        [None] * n,
        st,
    )
    assert narr == ["none"] * (n - 1) + ["bottom"]


def test_classify_bottom_needs_min_trend_days():
    narr = _classify(
        price_state=["down", "down"],
        l1=[95, 95],
        l3=[50, 50],
        vol_atr_up=[True, True],
        price_atr_down=[True, True],
    )
    assert narr == ["none", "none"]


def test_classify_bottom_via_move_down_without_trend_days():
    """Short down run bottoms when 5d ATR drop is strictly below the settings multiple."""
    narr = _classify(
        price_state=["down", "down"],
        l1=[95, 95],
        l3=[50, 50],
        vol_atr_up=[True, True],
        price_atr_down=[True, True],
        price_move_5d_ok=[False, False],
        price_move_5d_atr=[-4.0, -5.0],
        st=_s(bottom_move_atr_mult=4),
    )
    assert narr == ["none", "bottom"]


def test_classify_bottom_move_equal_threshold_not_enough():
    narr = _classify(
        price_state=["down", "down"],
        l1=[95, 95],
        l3=[50, 50],
        vol_atr_up=[True, True],
        price_atr_down=[True, True],
        price_move_5d_atr=[-4.0, -4.0],
        st=_s(bottom_move_atr_mult=4),
    )
    assert narr == ["none", "none"]


def test_classify_bottom_move_respects_settings_multiple():
    common = dict(
        price_state=["down", "down"],
        l1=[95, 95],
        l3=[50, 50],
        vol_atr_up=[True, True],
        price_atr_down=[True, True],
        price_move_5d_atr=[-4.5, -4.5],
    )
    assert _classify(**common, st=_s(bottom_move_atr_mult=5)) == ["none", "none"]
    assert _classify(**common, st=_s(bottom_move_atr_mult=4)) == ["bottom", "bottom"]


def test_spx_apr_2025_bottom_anchors():
    """Live parquet: crash days with a short down run and a deep 5d drop → bottom."""
    bars = read_bars("us_spx_vix", PROJECT_ROOT / "data")
    if bars.empty:
        pytest.skip("us_spx_vix parquet missing")
    full = compute_p_v_link(bars, settings_for_market(load_settings(), "us_spx_vix"))
    by_date = dict(zip(full["dates"], full["daily"]["narrative"]))
    assert by_date.get("2025-04-07") == "bottom"
    assert by_date.get("2025-04-08") == "bottom"


def test_classify_top_needs_two_of_three_l1_and_one_l2():
    narr = _classify(
        price_state=["up"] * 5,
        price_atr_up=[False, False, False, True, True],
        price_atr_up_l2=[False, False, False, False, True],
    )
    assert narr == ["none", "none", "none", "none", "top"]


def test_classify_top_allows_l1_gap_in_three_day_window():
    """窗 [t-2,t]：L1 在 t-2 与 t，t-1 无；L2 在 t-2 → top。"""
    narr = _classify(
        price_state=["up"] * 5,
        price_atr_up=[False, False, True, False, True],
        price_atr_up_l2=[False, False, True, False, False],
    )
    assert narr == ["none", "none", "none", "none", "top"]


def test_classify_top_requires_t_has_l1():
    narr = _classify(
        price_state=["up"] * 5,
        price_atr_up=[False, False, True, True, False],
        price_atr_up_l2=[False, False, True, False, False],
    )
    assert narr[-1] == "none"


def test_classify_top_l2_counts_as_l1_via_nesting():
    """仅标 L2 的日仍计入「价上一级」（嵌套）。"""
    narr = _classify(
        price_state=["up"] * 5,
        price_atr_up=[False, False, False, False, False],
        price_atr_up_l2=[False, False, True, False, True],
    )
    assert narr[-1] == "top"


def test_classify_top_needs_move_5d_ok():
    narr = _classify(
        price_state=["up"] * 5,
        price_atr_up=[False, False, False, True, True],
        price_atr_up_l2=[False, False, False, False, True],
        price_move_5d_ok=[True, True, True, True, False],
    )
    assert narr == ["none", "none", "none", "none", "none"]


def test_classify_top_fails_without_three_day_window():
    narr = _classify(
        price_state=["up", "up"],
        price_atr_up=[True, True],
        price_atr_up_l2=[True, True],
    )
    assert narr == ["none", "none"]


def test_classify_top_needs_min_trend_days():
    narr = _classify(
        price_state=["up", "up"],
        price_atr_up=[True, True],
        price_atr_up_l2=[False, True],
    )
    assert narr == ["none", "none"]


def test_classify_coil_build_requires_quiet_price():
    base = dict(
        price_state=["range"],
        width_pct=[50],
        l1=[50],
        l3=[50],
        vol_atr_up=[True],
    )
    quiet = _classify(**base, price_atr_up=[False], price_atr_down=[False])
    blocked_down = _classify(**base, price_atr_up=[False], price_atr_down=[True])
    blocked_up = _classify(**base, price_atr_up=[True], price_atr_down=[False])
    assert quiet == ["coil_build"]
    assert blocked_down == ["none"]
    assert blocked_up == ["none"]


def test_classify_up_stable():
    narr = _classify(
        price_state=["up"],
        vol_state=["range"],
        l1=[70],
        l3=[90],
    )
    assert narr == ["up_stable"]


def test_classify_up_stable_fails_missing_vol_state():
    narr = _classify(
        price_state=["up"],
        vol_state=[None],
        l1=[70],
        l3=[90],
    )
    assert narr == ["none"]


def test_classify_dull_knife_needs_vol_range_or_up():
    down_vol = _classify(
        price_state=["down"], vol_state=["down"], l1=[70], l3=[90]
    )
    up_vol = _classify(
        price_state=["down"], vol_state=["up"], l1=[70], l3=[90]
    )
    assert down_vol == ["none"]
    assert up_vol == ["dull_knife"]


def test_classify_slaughter_suppress_does_not_block_up_stable():
    narr = _classify(
        price_state=["up"],
        vol_state=["range"],
        l1=[5],
        l3=[50],
        price_atr_up=[True],
        price_atr_up_l2=[True],
        vol_atr_up=[True],
    )
    assert narr == ["up_stable"]


def test_classify_slaughter_excludes_price1_vol1():
    narr = _classify(
        price_state=["up"],
        vol_state=[None],
        price_atr_up=[True],
        vol_atr_up=[True],
    )
    assert narr == ["none"]


def test_classify_slaughter_accepts_non_11_max_pairs():
    p2_v1 = _classify(
        price_state=["up"],
        vol_state=[None],
        price_atr_up=[True],
        price_atr_up_l2=[True],
        vol_atr_up=[True],
    )
    p1_v2 = _classify(
        price_state=["up"],
        vol_state=[None],
        price_atr_up=[True],
        vol_atr_up=[True],
        vol_atr_up_l2=[True],
    )
    p2_v2 = _classify(
        price_state=["up"],
        vol_state=[None],
        price_atr_up=[True],
        price_atr_up_l2=[True],
        vol_atr_up=[True],
        vol_atr_up_l2=[True],
    )
    p3_v1 = _classify(
        price_state=["up"],
        vol_state=[None],
        price_atr_up=[True],
        price_atr_up_l2=[True],
        price_atr_up_l3=[True],
        vol_atr_up=[True],
    )
    assert p2_v1 == ["short_slaughter"]
    assert p1_v2 == ["short_slaughter"]
    assert p2_v2 == ["short_slaughter"]
    assert p3_v1 == ["short_slaughter"]


def test_classify_slaughter_suppress_still_blocks():
    narr = _classify(
        price_state=["up"],
        vol_state=[None],
        l1=[5],
        l3=[50],
        price_atr_up=[True],
        price_atr_up_l2=[True],
        vol_atr_up=[True],
    )
    assert narr == ["none"]


def test_classify_slaughter_requires_non_range_price_state():
    """range / None 不进屠宰场；range 够格价上脉冲因陈仓须静 → none。"""
    pulses = dict(
        price_atr_up=[True],
        price_atr_up_l2=[True],
        vol_atr_up=[True],
    )
    in_up = _classify(price_state=["up"], vol_state=[None], **pulses)
    in_down = _classify(price_state=["down"], vol_state=[None], **pulses)
    in_range = _classify(
        price_state=["range"],
        width_pct=[50],
        l1=[50],
        l3=[50],
        vol_state=[None],
        **pulses,
    )
    missing = _classify(price_state=[None], vol_state=[None], **pulses)
    assert in_up == ["short_slaughter"]
    assert in_down == ["short_slaughter"]
    assert in_range == ["none"]
    assert missing == ["none"]


def test_mutex_bottom_beats_top():
    class DownAndUp:
        def __eq__(self, other):
            if isinstance(other, DownAndUp):
                return True
            return other in {"down", "up"}

        def __hash__(self):
            return hash(("down", "up"))

    narr = _classify(
        price_state=[DownAndUp()] * 5,
        l1=[95] * 5,
        l3=[90] * 5,
        price_atr_up=[True] * 5,
        price_atr_up_l2=[True] * 5,
        vol_atr_up=[True] * 5,
        price_atr_down=[True] * 5,
    )
    assert narr[-1] == "bottom"


def test_ops_table():
    assert _ops_for("bottom") == ("flat", "open")
    assert _ops_for("top") == ("open", "flat")
    assert _ops_for("short_slaughter") == ("stop", "hold")
    assert _ops_for("up_stable") == ("stop", "open")
    assert _ops_for("coil_build") == ("open", "flat")
    assert _ops_for("dull_knife") == ("open", "stop")
    assert _ops_for("none") == ("none", "none")


def test_armed_ops_gate_up_stable_and_dull_knife():
    assert _armed_ops("up_stable", break_upper=True, break_lower=False) == (
        "stop",
        "open",
    )
    assert _armed_ops("up_stable", break_upper=False, break_lower=False) == (
        "hold",
        "hold",
    )
    assert _armed_ops("dull_knife", break_upper=False, break_lower=True) == (
        "open",
        "stop",
    )
    assert _armed_ops("dull_knife", break_upper=False, break_lower=False) == (
        "hold",
        "hold",
    )
    assert _armed_ops("top", break_upper=False, break_lower=False) == ("open", "flat")


def test_true_range_first_bar_is_hl():
    high = pd.Series([12.0, 13.0])
    low = pd.Series([8.0, 9.0])
    close = pd.Series([11.0, 10.0])
    tr = true_range(high, low, close)
    assert tr.iloc[0] == pytest.approx(4.0)
    assert tr.iloc[1] == pytest.approx(4.0)


def test_true_atr_excludes_today():
    close = pd.Series([10.0, 11.0, 12.0, 16.0])
    atr = true_atr(close, close, close, 2)
    assert atr.iloc[3] == pytest.approx(1.0)


def test_true_atr_uses_high_low():
    close = pd.Series([10.0, 10.0, 10.0, 10.0])
    high = pd.Series([10.0, 12.0, 12.0, 20.0])
    low = pd.Series([10.0, 8.0, 8.0, 10.0])
    atr = true_atr(high, low, close, 2)
    assert atr.iloc[3] == pytest.approx(4.0)


def test_donchian_upper_from_yesterday():
    high = pd.Series([1.0, 2.0, 10.0, 100.0])
    low = pd.Series([0.5, 1.0, 9.0, 9.0])
    upper, _ = donchian_upper_lower(high, low, 3)
    assert upper.iloc[3] == pytest.approx(10.0)


def test_no_lookahead_prefix_stable():
    n = 40
    close = [100.0 + (i % 5) for i in range(n)]
    vol = [20.0 + (i % 3) * 0.2 for i in range(n)]
    settings = _s()
    full = compute_p_v_link(_bars(close, vol), settings)
    extra = _bars(close + [200.0], vol + [80.0])
    again = compute_p_v_link(extra, settings)
    assert again["cells"][:n] == full["cells"]
    assert again["short"]["positions"][:n] == full["short"]["positions"]


def test_bottom_emits_real_narrative_ops():
    # stay in down long enough for min_trend_days, then climax pulse → bottom
    close = [100.0] * 12 + [90.0, 88.0, 86.0, 84.0, 82.0, 70.0]
    vol = [10.0] * 17 + [40.0]
    full = compute_p_v_link(_bars(close, vol), _s())
    assert full["daily"]["price_state"][-1] == "down"
    assert full["daily"]["price_state_days"][-1] >= 5
    assert full["daily"]["price_atr_down"][-1] is True
    assert full["daily"]["vol_atr_up"][-1] is True
    assert full["daily"]["narrative"][-1] == "bottom"
    assert full["cells"][-1] == "flat"
    assert full["daily"]["short_op"][-1] == "flat"
    assert full["daily"]["long_op"][-1] == "open"


def test_coil_build_emits_short_open():
    close, vol = _coil_close_vol(high_l=False)
    full = compute_p_v_link(_bars(close, vol), _s())
    assert full["daily"]["narrative"][-1] == "coil_build"
    assert full["cells"][-1] == "open"
    assert full["daily"]["l_pct"][-1] < 80


def test_high_l_coil_vol_pulse_is_none():
    close, vol = _coil_close_vol(high_l=True)
    full = compute_p_v_link(_bars(close, vol), _s())
    assert full["daily"]["l_pct"][-1] >= 80
    assert full["daily"]["price_coil"][-1] is True
    assert full["daily"]["vol_atr_up"][-1] is True
    assert full["cells"][-1] == "none"
    assert full["cells"][-1] != "hold"


def test_wide_range_vol_atr_is_none_not_open_or_hold():
    close = []
    for i in range(16):
        close.append(80.0 if i % 2 == 0 else 120.0)
    close.append(100.0)
    vol = [40.0] * 8 + [15.0] * 8 + [18.0]
    full = compute_p_v_link(_bars(close, vol), _s())
    assert full["daily"]["price_state"][-1] == "range"
    assert full["cells"][-1] == "none"
    assert full["cells"][-1] != "open"
    assert full["cells"][-1] != "hold"


def test_stop_on_dual_tr_pulse():
    close = [100.0] * 16 + [110.0]
    vol = [20.0] * 16 + [28.0]
    full = compute_p_v_link(_bars(close, vol), _s())
    assert full["cells"][-1] == "stop"


def test_short_book_open_flat():
    # coil_build opens short; bottom emits flat and closes short
    close, vol = _coil_close_vol(high_l=False)
    close2 = list(close) + [90.0, 88.0, 86.0, 84.0, 82.0, 50.0]
    vol2 = list(vol) + [15.0, 15.0, 15.0, 15.0, 15.0, 50.0]
    full = compute_p_v_link(_bars(close2, vol2), _s())
    sides = {(m["date"], m["side"], m["kind"]) for m in full["short"]["markers"]}
    assert any(s == "sell" and k == "open" for _, s, k in sides)
    assert any(s == "buy" and k == "close" for _, s, k in sides)
    assert "long" not in full["short"]["positions"]


def test_long_book_bottom_is_open():
    close = [100.0] * 12 + [90.0, 88.0, 86.0, 84.0, 82.0, 70.0]
    vol = [10.0] * 17 + [40.0]
    full = compute_p_v_link(_bars(close, vol), _s())
    opens = [m for m in full["long"]["markers"] if m["kind"] == "open"]
    assert opens
    assert opens[0]["side"] == "buy"
    assert full["long"]["positions"][-1] == "long"


def test_flat_hold_and_stop_do_not_enter():
    close = [100.0] * 16 + [80.0] * 4
    vol = [20.0] * 16 + [18.0] * 4
    full = compute_p_v_link(_bars(close, vol), _s())
    assert full["cells"][-1] in {"hold", "none"}
    assert full["short"]["positions"][-1] == "flat"
    assert full["long"]["positions"][-1] == "flat"
    assert full["ls"]["positions"][-1] == "flat"


def test_long_stop_closes_without_opening_short():
    # bottom 开多；之后 dull_knife 且当日破下沿 → 多损平仓（ls 反手关，断言 close）
    close = [100.0] * 12 + [90.0, 88.0, 86.0, 84.0, 82.0, 70.0]
    close += [75.0, 76.0, 77.0, 78.0, 79.0, 80.0, 55.0]
    vol = [30.0] * 12 + [10.0, 10.0, 10.0, 10.0, 10.0, 50.0]
    vol += [20.0] * 6 + [22.0]
    full = compute_p_v_link(
        _bars(close, vol), _s(ls_reverse_dull_knife=False)
    )
    long_closes = [m for m in full["long"]["markers"] if m["kind"] == "close"]
    assert long_closes
    stop_close = next(m for m in long_closes if m["narrative"] == "dull_knife")
    idx = full["dates"].index(stop_close["date"])
    assert full["daily"]["long_op"][idx] == "stop"
    assert full["long"]["positions"][idx] == "flat"
    assert full["ls"]["positions"][idx] == "flat"
    ls = [x for x in full["ls"]["markers"] if x["date"] == stop_close["date"]]
    assert ls and ls[0]["kind"] == "close" and ls[0]["side"] == "sell"


def test_short_stop_closes_without_opening_long():
    close, vol = _coil_close_vol(high_l=False)
    close2 = list(close) + [100.0, 112.0]
    vol2 = list(vol) + [16.0, 28.0]
    full = compute_p_v_link(_bars(close2, vol2), _s())
    assert full["cells"][-1] == "stop"
    assert full["short"]["positions"][-1] == "flat"
    assert full["long"]["positions"][-1] == "flat"
    assert full["ls"]["positions"][-1] == "flat"
    closes = [m for m in full["ls"]["markers"] if m["date"] == full["dates"][-1]]
    assert closes and closes[0]["kind"] == "close" and closes[0]["side"] == "buy"


def test_bottom_opens_long_and_reverses_ls_short():
    close, vol = _coil_close_vol(high_l=False)
    close2 = list(close) + [90.0, 88.0, 86.0, 84.0, 82.0, 50.0]
    vol2 = list(vol) + [15.0, 15.0, 15.0, 15.0, 15.0, 50.0]
    full = compute_p_v_link(_bars(close2, vol2), _s())
    assert full["cells"][-1] == "flat"
    assert full["short"]["positions"][-1] == "flat"
    assert full["long"]["positions"][-1] == "long"
    assert full["ls"]["positions"][-1] == "long"


def test_ls_default_r1_reverses_on_bottom():
    close, vol = _coil_close_vol(high_l=False)
    close2 = list(close) + [90.0, 88.0, 86.0, 84.0, 82.0, 50.0]
    vol2 = list(vol) + [15.0, 15.0, 15.0, 15.0, 15.0, 50.0]
    full = compute_p_v_link(_bars(close2, vol2), _s())
    reversals = [m for m in full["ls"]["markers"] if m["kind"] == "reverse"]
    assert reversals
    assert reversals[-1]["side"] == "buy"
    assert reversals[-1]["narrative"] == "bottom"
    idx = full["dates"].index(reversals[-1]["date"])
    assert full["ls"]["positions"][idx] == "long"
    holds = full["ls"]["holds"]
    assert holds
    assert not any(h["end"] < h["start"] for h in holds)


def test_warmup_blocks_entries():
    close = [100.0] * 5
    vol = [20.0] * 5
    full = compute_p_v_link(_bars(close, vol), _s(warmup_bars=5))
    assert full["short"]["positions"] == ["flat"] * 5
    assert full["short"]["markers"] == []


def test_insufficient_percentile_samples_cannot_enter_or_exit():
    close, vol = _coil_close_vol(high_l=False)
    n = len(close) + 1
    full = compute_p_v_link(
        _bars(close, vol),
        _s(min_percentile_samples=n, min_percentile_samples_l1=n),
    )
    assert full["daily"]["l_pct"][-1] is None
    assert full["cells"][-1] == "none"
    assert full["short"]["positions"][-1] == "flat"
    assert full["long"]["positions"][-1] == "flat"
    assert full["ls"]["positions"][-1] == "flat"


def test_l1_populates_when_one_year_has_200_bars_but_not_252():
    n = 220
    full = compute_p_v_link(
        _bars([100.0] * n, [20.0] * n),
        _s(
            min_percentile_samples=252,
            min_percentile_samples_l1=200,
            percentile_years=3,
            percentile_years_l1=1,
        ),
    )
    assert full["daily"]["l1_pct"][-1] is not None
    assert full["daily"]["l3_pct"][-1] is None
    assert full["daily"]["l_pct"][-1] is None


def test_l1_still_missing_below_l1_floor():
    n = 199
    full = compute_p_v_link(
        _bars([100.0] * n, [20.0] * n),
        _s(
            min_percentile_samples=252,
            min_percentile_samples_l1=200,
            percentile_years=3,
            percentile_years_l1=1,
        ),
    )
    assert full["daily"]["l1_pct"][-1] is None


def test_transition_rejects_unknown_book():
    with pytest.raises(ValueError, match="unknown book: 'nope'"):
        _transition("flat", "none", "nope")


def test_transition_uses_narratives_for_single_side_books():
    assert _transition("flat", "coil_build", "short")[0] == "short"
    assert _transition("short", "bottom", "short")[0] == "flat"
    assert _transition("flat", "bottom", "long")[0] == "long"
    assert _transition(
        "long", "dull_knife", "long", break_lower=True
    )[0] == "flat"


@pytest.mark.parametrize(
    ("narrative", "old", "expected", "kind"),
    [
        ("bottom", "short", "long", "reverse"),
        ("bottom", "flat", "long", "open"),
        ("bottom", "long", "long", None),
        ("top", "long", "short", "reverse"),
        ("top", "flat", "short", "open"),
        ("top", "short", "short", None),
        ("coil_build", "long", "short", "reverse"),
        ("short_slaughter", "short", "flat", "close"),
        ("short_slaughter", "long", "long", None),
        ("short_slaughter", "flat", "flat", None),
        ("up_stable", "short", "flat", "close"),
        ("up_stable", "flat", "long", "open"),
        ("up_stable", "long", "long", None),
        ("dull_knife", "long", "flat", "close"),
        ("dull_knife", "short", "short", None),
        ("dull_knife", "flat", "short", "open"),
    ],
)
def test_ls_r1_transition_table(narrative, old, expected, kind):
    state, marker = _transition(
        old, narrative, "ls", break_upper=True, break_lower=True
    )
    assert state == expected
    assert (marker and marker["kind"]) == kind
    if marker:
        assert marker["narrative"] == narrative
        assert marker["short_op"] in {"open", "flat", "stop", "hold", "none"}
        assert marker["long_op"] in {"open", "flat", "stop", "hold", "none"}


def test_ls_optional_reversals_are_independent():
    assert _transition(
        "short", "short_slaughter", "ls", reverse_slaughter=True
    )[0] == "long"
    assert _transition(
        "short",
        "up_stable",
        "ls",
        reverse_up_stable=True,
        break_upper=True,
    )[0] == "long"
    assert _transition(
        "long", "dull_knife", "ls", reverse_dull=True, break_lower=True
    )[0] == "short"
    assert _transition(
        "short", "short_slaughter", "ls", reverse_up_stable=True
    )[0] == "flat"


def test_single_book_up_stable_and_dull_knife_open_from_flat():
    assert _transition("flat", "up_stable", "long", break_upper=True)[0] == "long"
    assert _transition("long", "up_stable", "long", break_upper=True)[0] == "long"
    assert _transition("flat", "up_stable", "short", break_upper=True)[0] == "flat"
    assert _transition("flat", "dull_knife", "short", break_lower=True)[0] == "short"
    assert _transition("short", "dull_knife", "short", break_lower=True)[0] == "short"
    assert _transition("flat", "dull_knife", "long", break_lower=True)[0] == "flat"


def test_unarmed_break_holds_positions():
    assert _transition("flat", "up_stable", "long", break_upper=False)[0] == "flat"
    assert _transition("short", "up_stable", "short", break_upper=False)[0] == "short"
    assert _transition(
        "short", "up_stable", "ls", reverse_up_stable=True, break_upper=False
    ) == ("short", None)
    assert _transition("flat", "dull_knife", "short", break_lower=False)[0] == "flat"
    assert _transition("long", "dull_knife", "long", break_lower=False)[0] == "long"
    assert _transition(
        "long", "dull_knife", "ls", reverse_dull=True, break_lower=False
    ) == ("long", None)


def test_run_ls_reads_reverse_flags_from_settings():
    st = _s(
        warmup_bars=0,
        ls_reverse_short_slaughter=True,
        ls_reverse_up_stable=False,
    ).p_v_link
    ran = _run_book(
        ["coil_build", "short_slaughter"],
        ["2026-01-01", "2026-01-02"],
        [True, True],
        0,
        "ls",
        st,
        break_upper=[False, False],
        break_lower=[False, False],
    )
    assert ran["positions"] == ["short", "long"]


def test_compute_cells_use_only_new_ops():
    full = compute_p_v_link(_bars([100.0] * 20, [20.0] * 20), _s())
    assert set(full["cells"]) <= {"open", "flat", "stop", "hold", "none"}


def test_slice_intersects_holds():
    close, vol = _coil_close_vol(high_l=False)
    close2 = list(close) + [100.0] * 6
    vol2 = list(vol) + [16.0] * 6
    full = compute_p_v_link(_bars(close2, vol2), _s())
    window = full["dates"][-4:]
    sliced = slice_p_v_link(full, window)
    for h in sliced["short"]["holds"]:
        assert h["start"] >= window[0]
        assert h["end"] <= window[-1]
    last = window[-1]
    idx = full["dates"].index(last)
    assert sliced["short"]["cell"] == full["cells"][idx]


def test_missing_vol_is_none():
    close, vol = _coil_close_vol(high_l=False)
    df = _bars(close + [100.0], vol + [16.0])
    df.loc[df.index[-1], "vol_close"] = np.nan
    full = compute_p_v_link(df, _s())
    assert full["cells"][-1] == "none"
    if full["short"]["positions"][-2] == "short":
        assert full["short"]["positions"][-1] == "short"


GEOM_KEYS = (
    "price_abs_diff",
    "price_tr",
    "price_true_atr",
    "vol_abs_diff",
    "vol_tr",
    "vol_true_atr",
    "donchian_upper",
    "donchian_lower",
    "price_diff",
    "vol_diff",
)

DIR_KEYS = (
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
)


def test_compute_p_v_link_exposes_daily_pcl():
    close = [100.0] * 16 + [110.0]
    vol = [20.0] * 16 + [28.0]
    full = compute_p_v_link(_bars(close, vol), _s())
    daily = full["daily"]
    n = len(full["dates"])
    assert len(daily["cell"]) == n
    assert daily["cell"] == full["cells"]
    for key in (
        "price_state",
        "price_state_days",
        "vol_state",
        "price_coil",
        "price_move_5d_atr",
        "price_move_5d_ok",
        "l1_pct",
        "l3_pct",
        "l_pct",
        "w_pct",
        *DIR_KEYS,
        *GEOM_KEYS,
    ):
        assert len(daily[key]) == n, key
    assert daily["l_pct"] == daily["l3_pct"]
    assert all(
        (d is None) == (s is None) for d, s in zip(daily["price_state_days"], daily["price_state"])
    )
    assert all(
        d is None or (isinstance(d, int) and d >= 1)
        for d in daily["price_state_days"]
    )
    assert all(
        (r is None) == (ok is None)
        for r, ok in zip(daily["price_move_5d_atr"], daily["price_move_5d_ok"])
    )
    assert daily["price_atr_up"][-1] is True
    assert daily["vol_atr_up"][-1] is True
    assert daily["price_atr_down"][-1] is False
    assert daily["vol_atr_down"][-1] is False
    assert daily["cell"][-1] == "stop"
    assert set(daily["vol_state"]) <= {None, "up", "down", "range"}
    assert daily["price_abs_diff"][-1] == pytest.approx(10.0)
    assert daily["vol_abs_diff"][-1] == pytest.approx(8.0)
    assert daily["price_diff"][-1] == pytest.approx(10.0)
    assert daily["vol_diff"][-1] == pytest.approx(8.0)
    assert daily["price_tr"][-1] == pytest.approx(10.0)
    assert daily["donchian_upper"][-1] is not None
    assert daily["donchian_lower"][-1] is not None


def test_pulse_tiers_nested_tr_book():
    """TR just above 1.5×ATR → L1+L2 true, L3 false."""
    close = [100.0] * 10 + [100.0, 101.0, 102.0, 103.0, 104.7]
    vol = [20.0] * 14 + [20.0]
    full = compute_p_v_link(_bars(close, vol), _s(atr_n=3, donchian_n=3))
    daily = full["daily"]
    # Last ΔC = 1.7; ATR≈1 → 1.7 > 1.5, 1.7 < 2
    assert daily["price_true_atr"][-1] == pytest.approx(1.0)
    assert daily["price_diff"][-1] == pytest.approx(1.7)
    assert daily["price_atr_up"][-1] is True
    assert daily["price_atr_up_l2"][-1] is True
    assert daily["price_atr_up_l3"][-1] is False


def test_l_pct_aliases_l3():
    full = compute_p_v_link(_bars([100.0] * 20, [20.0] * 20), _s())
    assert full["daily"]["l_pct"] == full["daily"]["l3_pct"]
    assert "l1_pct" in full["daily"]


def test_tr_crash_sets_price_atr_down():
    close = [100.0] * 16 + [90.0]
    high = [100.0] * 16 + [140.0]
    low = [100.0] * 16 + [90.0]
    vol = [20.0] * 16 + [28.0]
    vol_high = [20.0] * 16 + [32.0]
    vol_low = [20.0] * 16 + [20.0]
    full = compute_p_v_link(_bars(close, vol, high, low, vol_high, vol_low), _s())
    assert full["daily"]["price_atr_up"][-1] is False
    assert full["daily"]["price_atr_down"][-1] is True
    assert full["cells"][-1] != "stop"


def test_slice_p_v_link_daily_aligns_to_window():
    n = 40
    close = [100.0 + (i % 5) for i in range(n)]
    vol = [20.0 + (i % 3) * 0.2 for i in range(n)]
    full = compute_p_v_link(_bars(close, vol), _s())
    window = full["dates"][-10:]
    sliced = slice_p_v_link(full, window)
    assert len(sliced["daily"]["cell"]) == 10
    assert sliced["daily"]["cell"] == full["cells"][-10:]
    assert sliced["daily"]["price_state"] == full["daily"]["price_state"][-10:]
    assert sliced["daily"]["l_pct"] == full["daily"]["l_pct"][-10:]
    for key in (*GEOM_KEYS, "price_atr_down", "vol_atr_down"):
        assert sliced["daily"][key] == full["daily"][key][-10:], key


def test_missing_hl_tr_equals_abs_close_diff():
    close = pd.Series([10.0, 13.0, 12.0])
    filled_h = close
    filled_l = close
    tr = true_range(filled_h, filled_l, close)
    assert tr.iloc[1] == pytest.approx(3.0)
    assert tr.iloc[2] == pytest.approx(1.0)


def test_tr_crash_is_not_stop():
    close = [100.0] * 16 + [90.0]
    high = [100.0] * 16 + [140.0]
    low = [100.0] * 16 + [90.0]
    vol = [20.0] * 16 + [28.0]
    vol_high = [20.0] * 16 + [32.0]
    vol_low = [20.0] * 16 + [20.0]
    full = compute_p_v_link(_bars(close, vol, high, low, vol_high, vol_low), _s())
    assert full["daily"]["price_atr_up"][-1] is False
    assert full["cells"][-1] != "stop"


def test_tr_stop_on_up_day_true_range():
    close = [100.0 + i * 5.0 for i in range(16)] + [176.0]
    high = [c for c in close[:-1]] + [200.0]
    low = list(close)
    vol = [20.0 + i * 1.0 for i in range(16)] + [36.0]
    vol_high = [v for v in vol[:-1]] + [50.0]
    vol_low = list(vol)
    full = compute_p_v_link(_bars(close, vol, high, low, vol_high, vol_low), _s())
    assert full["daily"]["price_atr_up"][-1] is True
    assert full["daily"]["vol_atr_up"][-1] is True
    assert full["cells"][-1] == "stop"


def test_tr_no_lookahead_prefix_stable():
    n = 40
    close = [100.0 + (i % 5) for i in range(n)]
    high = [c + 1.0 for c in close]
    low = [c - 1.0 for c in close]
    vol = [20.0 + (i % 3) * 0.2 for i in range(n)]
    vol_high = [v + 0.5 for v in vol]
    vol_low = [v - 0.5 for v in vol]
    settings = _s()
    bars = _bars(close, vol, high, low, vol_high, vol_low)
    full = compute_p_v_link(bars, settings)
    extra = _bars(
        close + [200.0],
        vol + [80.0],
        high + [250.0],
        low + [150.0],
        vol_high + [90.0],
        vol_low + [70.0],
    )
    again = compute_p_v_link(extra, settings)
    assert again["cells"][:n] == full["cells"]
    assert again["short"]["positions"][:n] == full["short"]["positions"]


def test_sticky_atr_mult_is_two():
    assert STICKY_ATR_MULT == 2


def test_sticky_two_nonconsecutive_breaches_exit_up():
    close = pd.Series([50.0, 101.0, 90.0, 79.0, 90.0, 70.0, 85.0, 85.0])
    upper = pd.Series([100.0] * 8)
    lower = pd.Series([0.0] * 8)
    atr = pd.Series([10.0] * 8)
    states = _sticky_states(close, upper, lower, atr)
    assert states[1] == "up"
    assert states[2] == "up"
    assert states[3] == "up"
    assert states[4] == "up"
    assert states[5] == "range"
    assert states[6] == "range"


def test_sticky_same_side_rebreak_keeps_breach_count():
    close = pd.Series([50.0, 101.0, 79.0, 102.0, 70.0, 90.0])
    upper = pd.Series([100.0] * 6)
    lower = pd.Series([0.0] * 6)
    atr = pd.Series([10.0] * 6)
    states = _sticky_states(close, upper, lower, atr)
    assert states[1] == "up"
    assert states[2] == "up"
    assert states[3] == "up"
    assert states[4] == "range"


def test_sticky_tr_uses_low_for_up_exit():
    close = pd.Series([50.0, 101.0, 95.0, 95.0, 95.0, 95.0])
    high = pd.Series([50.0, 101.0, 96.0, 96.0, 96.0, 96.0])
    low = pd.Series([50.0, 100.0, 79.0, 90.0, 70.0, 90.0])
    upper = pd.Series([100.0] * 6)
    lower = pd.Series([0.0] * 6)
    atr = pd.Series([10.0] * 6)
    tr_states = _sticky_states(close, upper, lower, atr, high=high, low=low)
    assert tr_states[2] == "up"
    assert tr_states[4] == "range"


def test_sticky_missing_atr_does_not_count():
    close = pd.Series([50.0, 101.0, 70.0, 70.0, 70.0])
    upper = pd.Series([100.0] * 5)
    lower = pd.Series([0.0] * 5)
    atr = pd.Series([10.0, 10.0, float("nan"), 10.0, 10.0])
    states = _sticky_states(close, upper, lower, atr)
    assert states[1] == "up"
    assert states[2] == "up"
    assert states[3] == "up"
    assert states[4] == "range"


def test_sticky_down_two_breaches():
    close = pd.Series([50.0, -1.0, 10.0, 25.0, 10.0, 30.0, 15.0])
    upper = pd.Series([100.0] * 7)
    lower = pd.Series([0.0] * 7)
    atr = pd.Series([10.0] * 7)
    states = _sticky_states(close, upper, lower, atr)
    assert states[1] == "down"
    assert states[2] == "down"
    assert states[3] == "down"
    assert states[4] == "down"
    assert states[5] == "range"


def test_sticky_flip_down_to_up_same_day():
    close = pd.Series([50.0, -1.0, 101.0])
    upper = pd.Series([100.0] * 3)
    lower = pd.Series([0.0] * 3)
    atr = pd.Series([10.0] * 3)
    states = _sticky_states(close, upper, lower, atr)
    assert states[1] == "down"
    assert states[2] == "up"


def test_daily_includes_w_pct():
    close = [100.0] * 16 + [110.0]
    vol = [20.0] * 16 + [28.0]
    full = compute_p_v_link(_bars(close, vol), _s())
    assert "w_pct" in full["daily"]
    assert len(full["daily"]["w_pct"]) == len(full["dates"])


def test_slice_preserves_w_pct():
    close = [100.0 + i for i in range(30)]
    vol = [20.0] * 30
    full = compute_p_v_link(_bars(close, vol), _s())
    sliced = slice_p_v_link(full, full["dates"][-10:])
    assert sliced["daily"]["w_pct"] == full["daily"]["w_pct"][-10:]


def test_compute_p_v_link_has_no_atr_kind_param():
    import inspect

    sig = inspect.signature(compute_p_v_link)
    assert "atr_kind" not in sig.parameters


def test_daily_omits_close_atr_fields():
    full = compute_p_v_link(_bars([100.0] * 30, [20.0] * 30), _s())
    daily = full["daily"]
    assert "price_close_atr" not in daily
    assert "vol_close_atr" not in daily
    assert "price_true_atr" in daily
    assert "price_tr" in daily
