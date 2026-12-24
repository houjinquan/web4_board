import json

import pandas as pd

from config import load_settings
from metrics.build_cache import rebuild_market_cache, rebuild_summary
from storage.margin_store import upsert_margin_ratio
from storage.parquet_store import upsert_bars


def test_rebuild_binds_group_unless_draft(tmp_path, monkeypatch):
    from dataclasses import replace

    from config import load_settings
    from metrics.build_cache import rebuild_market_cache
    from storage.parquet_store import upsert_bars

    df = pd.DataFrame({
        "date": pd.date_range("2026-01-01", periods=30, freq="B"),
        "underlying_close": [100 + i for i in range(30)],
        "vol_close": [20 + i * 0.05 for i in range(30)],
        "source": ["test"] * 30,
    })
    upsert_bars("us_aapl_vxapl", df, tmp_path)
    seen = []

    def capture(bars, range_code, settings, **_extra):
        seen.append(settings.p_v_link.atr_n)
        return {"dates": [], "underlying_return_pct": []}

    monkeypatch.setattr("metrics.build_cache.build_series_payload", capture)
    monkeypatch.setattr(
        "metrics.build_cache.settings_for_market",
        lambda settings, market_id, config_dir=None: replace(
            settings, p_v_link=replace(settings.p_v_link, atr_n=7)
        ),
    )
    rebuild_market_cache("us_aapl_vxapl", tmp_path, load_settings())
    assert seen[0] == 7
    seen.clear()
    draft = replace(load_settings(), p_v_link=replace(load_settings().p_v_link, atr_n=9))
    rebuild_market_cache("us_aapl_vxapl", tmp_path, draft, bind_group=False)
    assert seen[0] == 9


def test_market_cache_has_required_keys(tmp_path):
    df = pd.DataFrame(
        {
            "date": pd.date_range("2026-01-01", periods=30, freq="B"),
            "underlying_close": [100 + i for i in range(30)],
            "vol_close": [20 + i * 0.05 for i in range(30)],
            "source": ["test"] * 30,
        }
    )
    upsert_bars("us_spx_vix", df, tmp_path)
    card = rebuild_market_cache("us_spx_vix", tmp_path, load_settings())
    for k in [
        "vol_last",
        "vol_change_1d",
        "vol_change_1d_pct",
        "vol_change_5d",
        "vol_percentile",
        "vol_percentile_5y",
        "underlying_last",
        "underlying_change_1d",
        "underlying_change_1d_pct",
        "divergence",
        "as_of",
        "stale",
        "underlying_return_1m",
        "market_regime",
        "stats_by_window",
    ]:
        assert k in card
    assert card["vol_percentile_5y"] is not None
    assert card["underlying_last"] == 129.0
    assert abs(card["underlying_change_1d"] - 1.0) < 1e-9
    assert abs(card["underlying_change_1d_pct"] - (1.0 / 128.0) * 100.0) < 1e-6
    assert card["divergence"]["code"] in {"down_no_panic", "flat_but_panic", "none"}
    assert set(card["stats_by_window"]) == {"10Y", "5Y", "3Y", "1Y", "6M", "3M", "1M", "YTD"}
    assert set(card["series_by_range"]) >= {"1M", "3M", "6M", "1Y", "3Y", "5Y", "10Y", "YTD", "ALL"}
    assert card["market_regime"]["vol_zone"] in {"low", "mid", "high"}


def test_cn_market_cache_includes_margin_overlay(tmp_path):
    df = pd.DataFrame(
        {
            "date": pd.date_range("2026-01-01", periods=30, freq="B"),
            "underlying_close": [3.0 + i * 0.01 for i in range(30)],
            "vol_close": [18 + i * 0.05 for i in range(30)],
            "source": ["akshare"] * 30,
        }
    )
    upsert_bars("cn_50etf_qvix", df, tmp_path)
    upsert_margin_ratio(
        pd.DataFrame(
            {
                "date": pd.date_range("2026-01-01", periods=30, freq="B"),
                "ratio_pct": [8.0 + i * 0.1 for i in range(30)],
                "source": ["ifund"] * 30,
            }
        ),
        tmp_path,
    )
    card = rebuild_market_cache("cn_50etf_qvix", tmp_path, load_settings())
    series = card["series_by_range"]["3M"]
    assert series["margin_values"]
    assert series["margin_excited_line"] == 10.0
    assert series["margin_source"] == "ifund"


def test_previous_named_narrative_walks_back_past_none():
    from metrics.build_cache import latest_narrative, previous_named_narrative

    settings = load_settings()
    card = {
        "series_by_range": {
            settings.default_range: {
                "p_v_link": {
                    "daily": {"narrative": ["top", "bottom", "none", "none"]},
                }
            }
        }
    }
    assert latest_narrative(card, settings) == "none"
    assert previous_named_narrative(card, settings) == "bottom"


def test_previous_named_narrative_none_when_all_unnamed():
    from metrics.build_cache import previous_named_narrative

    settings = load_settings()
    card = {
        "series_by_range": {
            settings.default_range: {
                "p_v_link": {"daily": {"narrative": ["none", "none"]}},
            }
        }
    }
    assert previous_named_narrative(card, settings) is None


def test_summary_card_keeps_latest_narrative(tmp_path):
    df = pd.DataFrame(
        {
            "date": pd.date_range("2024-01-02", periods=40, freq="B"),
            "underlying_close": [100 + i for i in range(40)],
            "vol_close": [18 + (i % 5) * 0.2 for i in range(40)],
            "source": ["test"] * 40,
        }
    )
    upsert_bars("us_spx_vix", df, tmp_path)
    settings = load_settings()
    card = rebuild_market_cache("us_spx_vix", tmp_path, settings)
    from metrics.build_cache import previous_named_narrative, write_market_cache

    write_market_cache(tmp_path, card)
    narratives = card["series_by_range"][settings.default_range]["p_v_link"]["daily"]["narrative"]
    summary = rebuild_summary(tmp_path, settings)
    row = next(item for item in summary["markets"] if item["id"] == "us_spx_vix")
    assert row["narrative"] == narratives[-1]
    assert row["narrative_prev"] == previous_named_narrative(card, settings)


def test_rebuild_summary_regime_counts_only_index_board(tmp_path):
    """高低恐慌只数 board=index；个股和大类资产不进入 high/low。"""

    def write_card(market_id: str, vol_percentile: float, board: str | None) -> None:
        path = tmp_path / "cache" / "markets" / f"{market_id}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        payload: dict = {
            "id": market_id,
            "vol_percentile": vol_percentile,
            "stale": False,
        }
        if board is not None:
            payload["board"] = board
        path.write_text(json.dumps(payload), encoding="utf-8")

    write_card("us_spx_vix", 10, "index")
    write_card("us_ndx_vxn", 12, "index")
    write_card("us_ewz_vxewz", 90, "index")
    write_card("us_aapl_vxapl", 95, None)
    write_card("us_gld_gvz", 96, "asset")

    summary = rebuild_summary(tmp_path, load_settings())
    params = summary["regime"]["params"]
    assert params["low_n"] == 2
    assert params["high_n"] == 1
    assert summary["regime"]["code"] == "low_vol"
    assert {row["id"] for row in summary["markets"]} == {
        "us_spx_vix",
        "us_ndx_vxn",
        "us_ewz_vxewz",
        "us_aapl_vxapl",
        "us_gld_gvz",
    }


def test_rebuild_market_cache_computes_strategies_once_across_ranges(tmp_path, monkeypatch):
    """Single-pass build: compute_market_p_v_link runs once per market, not 9x across ranges."""
    import metrics.series as series_mod

    dates = pd.bdate_range("2024-01-02", periods=90)
    bars = pd.DataFrame(
        {
            "date": dates,
            "underlying_close": [5000.0 + i for i in range(len(dates))],
            "vol_close": [15.0 + (i % 5) for i in range(len(dates))],
            "source": "test",
        }
    )
    upsert_bars("us_spx_vix", bars, tmp_path)

    calls = {"pv": 0}
    orig_pv = series_mod.compute_market_p_v_link

    def counting_pv(*args, **kwargs):
        calls["pv"] += 1
        return orig_pv(*args, **kwargs)

    monkeypatch.setattr(series_mod, "compute_market_p_v_link", counting_pv)
    card = rebuild_market_cache("us_spx_vix", tmp_path, load_settings())
    assert len(card["series_by_range"]) >= 8
    assert calls["pv"] == 1
