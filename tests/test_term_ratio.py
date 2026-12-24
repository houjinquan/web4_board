"""标普期限 Term ratio：VIX / 期限 VIX，共同交易日对齐，缓存里带比值序列。"""

import pandas as pd

from config import load_settings
from metrics.build_cache import rebuild_market_cache
from metrics.term_ratio import TERM_PERCENTILE_COLUMNS, add_term_ratio, join_term_base
from storage.parquet_store import upsert_bars

TERM_IDS = {
    "us_spx_vix1d",
    "us_spx_vix9d",
    "us_spx_vix3m",
    "us_spx_vix6m",
    "us_spx_vix1y",
    "us_spx_vixmo",
}


def _bars(dates, vol, und=None):
    n = len(dates)
    return pd.DataFrame(
        {
            "date": pd.to_datetime(dates),
            "underlying_close": und if und is not None else [100.0 + i for i in range(n)],
            "vol_close": vol,
            "source": ["test"] * n,
        }
    )


def test_join_keeps_only_common_dates_and_positive_term_close():
    term = _bars(["2026-01-02", "2026-01-05", "2026-01-06"], [20.0, 0.0, 22.0])
    base = _bars(["2026-01-02", "2026-01-06", "2026-01-07"], [18.0, 19.0, 21.0])
    out = join_term_base(term, base)
    assert list(out["date"].dt.strftime("%Y-%m-%d")) == ["2026-01-02", "2026-01-06"]
    assert list(out["base_vol_close"]) == [18.0, 19.0]


def test_add_term_ratio_is_vix_over_term_with_pct_change():
    joined = pd.DataFrame(
        {
            "date": pd.to_datetime(["2026-01-02", "2026-01-05", "2026-01-06"]),
            "vol_close": [20.0, 22.0, 11.0],
            "base_vol_close": [18.0, 22.0, 22.0],
        }
    )
    out = add_term_ratio(joined)
    assert abs(out["term_ratio"].iloc[0] - 0.9) < 1e-12
    assert abs(out["term_ratio"].iloc[1] - 1.0) < 1e-12
    assert abs(out["term_ratio"].iloc[2] - 2.0) < 1e-12
    assert pd.isna(out["term_ratio_change_pct"].iloc[0])
    assert abs(out["term_ratio_change_pct"].iloc[1] - (1.0 / 0.9 - 1.0) * 100.0) < 1e-9
    assert abs(out["term_ratio_change_pct"].iloc[2] - 100.0) < 1e-9


def test_term_cache_carries_ratio_series_and_hero_fields(tmp_path):
    dates = pd.bdate_range("2026-01-01", periods=60)
    vix = [20.0 + (i % 5) for i in range(60)]
    term = [18.0 + (i % 7) * 0.5 for i in range(60)]
    upsert_bars("us_spx_vix", _bars(dates, vix), tmp_path)
    upsert_bars("us_spx_vix3m", _bars(dates, term), tmp_path)

    card = rebuild_market_cache("us_spx_vix3m", tmp_path, load_settings())

    assert card["board"] == "term"
    assert card["term_ratio_last"] is not None
    expected_last = vix[-1] / term[-1]
    assert abs(card["term_ratio_last"] - expected_last) < 1e-9
    assert card["term_ratio_change_1d_pct"] is not None
    assert card["term_ratio_percentile"] is not None
    assert 0.0 <= card["term_ratio_percentile"] <= 100.0

    series = card["series_by_range"]["3M"]
    assert len(series["term_ratio"]) == len(series["dates"]) == len(series["base_vol_close"])
    assert len(series["term_ratio_change_pct"]) == len(series["dates"])
    assert series["base_vol_close"][-1] == vix[-1]
    for col in TERM_PERCENTILE_COLUMNS:
        assert col in series
        assert len(series[col]) == len(series["dates"])


def test_base_vix_percentiles_computed_before_joining_short_tenor():
    """基准 VIX 的 L1/L3 在完整 VIX 历史上先算，再对齐到较短期限（如 VIX1D）。"""
    all_dates = pd.bdate_range("2022-01-03", periods=400)
    base = _bars(all_dates, [15.0 + (i % 10) for i in range(400)])
    short_dates = all_dates[-50:]
    term = _bars(short_dates, [14.0 + (i % 7) for i in range(50)])

    out = add_term_ratio(join_term_base(term, base))
    assert len(out) == 50
    # 基准 VIX 已有 350+ 样本，L1（min 200）和 L3（min 252）在期限首日即有效
    assert pd.notna(out["base_vol_l1_pct"].iloc[0])
    assert pd.notna(out["base_vol_l3_pct"].iloc[0])
    # 期限序列仅 50 根，未满 200 / 252，应为空
    assert out["vol_l1_pct"].isna().all()
    assert out["vol_l3_pct"].isna().all()
    assert out["term_ratio_l1_pct"].isna().all()
    assert out["term_ratio_change_l1_pct"].isna().all()


def test_term_percentiles_populate_after_min_samples(tmp_path):
    """样本满 200 / 252 后，4 组 L1 / L3 全部产出 0–100 范围内的因果分位。"""
    dates = pd.bdate_range("2023-01-02", periods=300)
    vix = [16.0 + (i % 11) * 0.6 for i in range(300)]
    term = [15.0 + (i % 13) * 0.5 for i in range(300)]
    upsert_bars("us_spx_vix", _bars(dates, vix), tmp_path)
    upsert_bars("us_spx_vix3m", _bars(dates, term), tmp_path)

    card = rebuild_market_cache("us_spx_vix3m", tmp_path, load_settings())
    series = card["series_by_range"]["ALL"]
    for col in TERM_PERCENTILE_COLUMNS:
        vals = series[col]
        assert vals[0] is None
        assert vals[-1] is not None and 0.0 <= vals[-1] <= 100.0
    # L1 最少 200 样本：第 199 根（索引 198）为空，第 200 根（索引 199）有值
    assert series["vol_l1_pct"][198] is None
    assert series["vol_l1_pct"][199] is not None
    # L3 最少 252 样本：第 251 根（索引 250）为空，第 252 根（索引 251）有值
    assert series["vol_l3_pct"][250] is None
    assert series["vol_l3_pct"][251] is not None
    # 比值变化率首日 NaN，故第 200 根有效样本在索引 200
    assert series["term_ratio_change_l1_pct"][199] is None
    assert series["term_ratio_change_l1_pct"][200] is not None


def test_non_term_market_has_no_ratio_payload(tmp_path):
    dates = pd.bdate_range("2026-01-01", periods=30)
    upsert_bars("us_spx_vix", _bars(dates, [20.0 + i * 0.1 for i in range(30)]), tmp_path)

    card = rebuild_market_cache("us_spx_vix", tmp_path, load_settings())

    assert card["term_ratio_last"] is None
    assert "term_ratio" not in card["series_by_range"]["3M"]


def test_term_board_ids_match_markets_config():
    from api.refresh_service import term_market_ids

    assert set(term_market_ids()) == TERM_IDS


def test_term_cache_stats_by_window_carries_ratio_percentiles(tmp_path):
    dates = pd.bdate_range("2024-01-02", periods=30)
    upsert_bars("us_spx_vix", _bars(dates, [15.0 + i * 0.2 for i in range(30)]), tmp_path)
    upsert_bars("us_spx_vix3m", _bars(dates, [18.0 + i * 0.1 for i in range(30)]), tmp_path)

    card = rebuild_market_cache("us_spx_vix3m", tmp_path, load_settings())
    for win in ("1Y", "3Y", "5Y", "10Y"):
        pct = card["stats_by_window"][win]["term_ratio_percentile"]
        assert pct is not None and 0.0 <= pct <= 100.0


def test_term_frontend_contract():
    """期限详情：六格 hero、VIX 叠加线、第二张比值图；刷新本 tab 已移除。"""
    from pathlib import Path

    web = Path("web")
    risk = (web / "js" / "risk.js").read_text(encoding="utf-8")
    term_board = (web / "js" / "termBoard.js").read_text(encoding="utf-8")
    detail_board = (web / "js" / "detailBoard.js").read_text(encoding="utf-8")
    charts = (web / "js" / "charts.js").read_text(encoding="utf-8")
    html = (web / "index.html").read_text(encoding="utf-8")
    styles = (web / "styles.css").read_text(encoding="utf-8")

    assert "function termHeroHtml" in term_board
    assert "function ratioWindowPct" in term_board
    assert "export const TERM_CURVE_POINTS" in term_board
    assert "export function classifyTermStructure" in term_board
    assert "term-structure-panel" in term_board
    assert "term-structure-code" in term_board
    assert "marketUnderlyingChartTitle(" in risk
    core = (web / "js" / "core.js").read_text(encoding="utf-8")
    assert "export function marketUnderlyingChartTitle" in core
    assert "export function termTenorLabel" in core
    assert 'us_spx_vix: "SPY"' in core
    assert 'us_spx_vix3m: "3M"' in core
    assert "termTenorLabel(" in risk
    assert "s.vol_l1_pct" in risk
    assert "s.base_vol_l1_pct" in risk
    assert "s.term_ratio_l1_pct" in term_board
    assert "s.term_ratio_change_l1_pct" in term_board
    assert "hero-metrics-term" in term_board
    assert "termHeroHtml(d," in risk
    assert 'id="chart-r"' in risk
    assert "renderTermRatioChart(rChart, s)" in risk
    ratio_fn = term_board.split("export function renderTermRatioChart", 1)[1]
    assert 'type: "bar"' not in ratio_fn
    assert ratio_fn.count('type: "line"') >= 2
    assert "s.base_vol_close" in risk
    assert "overlay = null" in detail_board
    assert "overlaySeries" in detail_board
    assert '"chart-r"' in charts
    assert "#chart-r" in styles
    assert "hero-metrics-term" in styles
    assert "repeat(5, minmax(5.6rem, max-content))" in styles
    assert 'data-action="tab"' not in html

    import json

    for lang in ("zh-CN", "zh-TW", "en", "ja", "ko"):
        pack = json.loads((Path("web") / "i18n" / f"{lang}.json").read_text(encoding="utf-8"))
        assert "refresh" in pack and "tab" not in pack["refresh"]
        for key in (
            "termValue", "termRatio", "termValueChg1d", "termRatioChg1d",
            "termValuePct", "termRatioPct", "chartTermOverlayK", "chartTermRatio",
            "legendBaseVix", "legendTermRatio", "legendTermRatioChange", "termOverlayClose",
            "termPctPair", "termRatioPctLine", "termRatioChangePctLine",
            "termStructureTitle", "termStructureContango", "termStructureBack",
            "termStructureFlat", "termStructureRowVal", "termStructureRowRatio",
        ):
            assert pack["detail"][key], (lang, key)
