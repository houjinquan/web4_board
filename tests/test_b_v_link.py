# -*- coding: utf-8 -*-
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from strategy.b_v_link import B_V_LINK_IDS, simulate_legs

_NY = ZoneInfo("America/New_York")
ROOT = Path(__file__).resolve().parents[1]


def _flat_prices(dates):
    return [100.0] * len(dates), [100.0] * len(dates)


def _fills(trades):
    return [(row["date"], row["side"], row["position"]) for row in trades]


def test_us_switch_fills_both_legs_on_the_next_open():
    dates = ["2024-08-05", "2024-08-06", "2024-08-07", "2024-08-08"]
    opens, closes = _flat_prices(dates)
    signals = [
        datetime(2024, 8, 5, 16, 0, tzinfo=_NY),
        datetime(2024, 8, 6, 16, 0, tzinfo=_NY),
        datetime(2024, 8, 7, 16, 0, tzinfo=_NY),
        datetime(2024, 8, 8, 16, 0, tzinfo=_NY),
    ]
    out = simulate_legs(
        market_id="us_spx_vix",
        index_dates=dates,
        index_opens=opens,
        index_closes=closes,
        signal_times=signals,
        targets=["long", "long", "flat", "long"],
        narratives=["bottom", "none", "top", "bottom"],
        brk_dates=dates,
        brk_opens=opens,
        brk_closes=closes,
    )
    assert _fills(out["trades"]) == [
        ("2024-08-06", "buy", "long"),
        ("2024-08-08", "sell", "flat"),
        ("2024-08-08", "buy", "flat"),
    ]
    assert out["sleeve"][-1] == "brk"


def test_nikkei_buy_sells_brk_before_the_next_tokyo_open():
    dates = ["2024-08-02", "2024-08-05", "2024-08-06", "2024-08-07"]
    opens, closes = _flat_prices(dates)
    signals = [
        datetime(2024, 8, 2, 16, 0, tzinfo=_NY),
        datetime(2024, 8, 5, 16, 0, tzinfo=_NY),
        datetime(2024, 8, 6, 16, 0, tzinfo=_NY),
        datetime(2024, 8, 7, 16, 0, tzinfo=_NY),
    ]
    out = simulate_legs(
        market_id="jp_n225_jniv",
        index_dates=dates,
        index_opens=opens,
        index_closes=closes,
        signal_times=signals,
        targets=["flat", "long", "long", "long"],
        narratives=["none", "bottom", "none", "none"],
        brk_dates=dates,
        brk_opens=opens,
        brk_closes=closes,
    )
    assert _fills(out["trades"]) == [
        ("2024-08-05", "buy", "flat"),
        ("2024-08-06", "sell", "flat"),
        ("2024-08-07", "buy", "long"),
    ]
    assert out["sleeve"][-1] == "index"


def test_nikkei_sell_buys_brk_at_the_us_open_after_tokyo():
    dates = ["2024-08-02", "2024-08-05", "2024-08-06"]
    opens, closes = _flat_prices(dates)
    signals = [
        datetime(2024, 8, 2, 16, 0, tzinfo=_NY),
        datetime(2024, 8, 5, 16, 0, tzinfo=_NY),
        datetime(2024, 8, 6, 16, 0, tzinfo=_NY),
    ]
    out = simulate_legs(
        market_id="jp_n225_jniv",
        index_dates=dates,
        index_opens=opens,
        index_closes=closes,
        signal_times=signals,
        targets=["long", "flat", "flat"],
        narratives=["bottom", "top", "none"],
        brk_dates=dates,
        brk_opens=opens,
        brk_closes=closes,
    )
    assert _fills(out["trades"]) == [
        ("2024-08-05", "buy", "long"),
        ("2024-08-06", "sell", "flat"),
        ("2024-08-06", "buy", "flat"),
    ]
    assert out["sleeve"][-1] == "brk"


def test_frontend_ids_match_the_book():
    text = (ROOT / "web" / "js" / "returnOverlay.js").read_text(encoding="utf-8")
    for market_id in B_V_LINK_IDS:
        assert f'"{market_id}"' in text
    assert len(B_V_LINK_IDS) == 14
