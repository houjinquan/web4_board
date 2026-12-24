"""由 parquet 生成看板 JSON cache（不打外网）。"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

from config import (
    MarketConfig,
    Settings,
    group_for_board,
    load_markets,
    load_settings,
    settings_for_market,
)
from ingest.ifund import CN_MARKET_IDS, MARGIN_EXCITED_LINE
from metrics.divergence import detect_divergence
from metrics.percentile import expanding_percentile
from metrics.market_regime import classify_market_regime
from metrics.regime import build_regime_payload
from metrics.series import (
    build_series_payload,
    chart_range_codes,
    precompute_market_strategies,
    slice_bars_by_range,
)
from metrics.strategy_windows import market_strategy_metrics
from metrics.term_ratio import TERM_BASE_ID, TERM_BOARD, add_term_ratio, join_term_base
from metrics.window_stats import build_stats_by_window
from storage.file_lock import write_json_atomic
from storage.margin_store import read_margin_ratio
from storage.parquet_store import read_bars


def _ret_over_days(bars: pd.DataFrame, days: int) -> float:
    if len(bars) <= days:
        return 0.0
    return float(bars["underlying_close"].iloc[-1] / bars["underlying_close"].iloc[-1 - days] - 1.0)


def _vol_change(bars: pd.DataFrame, days: int) -> float:
    if len(bars) <= days:
        return 0.0
    return float(bars["vol_close"].iloc[-1] - bars["vol_close"].iloc[-1 - days])


def _last_change_pct(
    series: pd.Series,
    last_override: float | None = None,
) -> tuple[float | None, float | None, float | None]:
    """Return (last, 1d absolute change, 1d pct change)."""
    if series.empty:
        return None, None, None
    last = float(last_override) if last_override is not None else float(series.iloc[-1])
    if len(series) < 2:
        return last, None, None
    prev = float(series.iloc[-2])
    chg = last - prev
    pct = None if prev == 0 else (last / prev - 1.0) * 100.0
    return last, chg, pct


def _term_ratio_fields(bars: pd.DataFrame, settings: Settings) -> dict:
    """期限市场详情用的比值：最新值、1 日变化率、近 10 年分位（与 vol 分位同窗）。"""
    ratio = bars["term_ratio"].astype(float).dropna()
    if ratio.empty:
        return {"term_ratio_last": None, "term_ratio_change_1d_pct": None, "term_ratio_percentile": None}
    ratio_by_date = bars.set_index("date")["term_ratio"].astype(float).dropna()
    last = float(ratio_by_date.iloc[-1])
    pct, _ = expanding_percentile(ratio_by_date, last, years=settings.percentile_years)
    chg_last = bars["term_ratio_change_pct"].iloc[-1]
    return {
        "term_ratio_last": last,
        "term_ratio_change_1d_pct": None if pd.isna(chg_last) else float(chg_last),
        "term_ratio_percentile": pct,
    }


def rebuild_market_cache(
    market_id: str,
    data_dir: Path,
    settings: Settings | None = None,
    latest: dict | None = None,
    stale: bool = False,
    source: str = "",
    bind_group: bool = True,
) -> dict:
    """算分位、背离、分窗口统计、各 range 序列；A 股附加融资 overlay。"""
    settings = settings or load_settings()
    if bind_group:
        settings = settings_for_market(settings, market_id)
    market_cfg = next(m for m in load_markets() if m.id == market_id)
    bars = read_bars(market_id, data_dir)
    if market_cfg.board == TERM_BOARD:
        # 期限市场只在与基准 VIX 的共同交易日上计算，并带上比值序列。
        bars = add_term_ratio(join_term_base(bars, read_bars(TERM_BASE_ID, data_dir)))
    if bars.empty:
        return {
            "id": market_id,
            "p_v_link_ledger": "tr",
            "stale": True,
            "source": source,
            "as_of": None,
            "vol_last": None,
            "vol_change_1d": None,
            "vol_change_1d_pct": None,
            "vol_change_5d": None,
            "vol_percentile": None,
            "vol_percentile_5y": None,
            "percentile_window_years": 0.0,
            "term_ratio_last": None,
            "term_ratio_change_1d_pct": None,
            "term_ratio_percentile": None,
            "underlying_last": None,
            "underlying_change_1d": None,
            "underlying_change_1d_pct": None,
            "underlying_return_window": None,
            "underlying_return_1m": None,
            "market_regime": {"vol_zone": "mid", "vol_5d": "flat"},
            "stats_by_window": {},
            "divergence": {"code": "none", "message": ""},
            "series_by_range": {},
        }

    bars = bars.copy()
    bars["date"] = pd.to_datetime(bars["date"])
    vol_series = bars.set_index("date")["vol_close"]
    und_series = bars.set_index("date")["underlying_close"]
    vol_override = float(latest["vol_close"]) if latest and latest.get("vol_close") is not None else None
    und_override = (
        float(latest["underlying_close"])
        if latest and latest.get("underlying_close") is not None
        else None
    )
    vol_last, vol_chg_1d, vol_chg_1d_pct = _last_change_pct(vol_series, vol_override)
    underlying_last, und_chg_1d, und_chg_1d_pct = _last_change_pct(und_series, und_override)
    vol_pct, actual_years = expanding_percentile(
        vol_series, vol_last, years=settings.percentile_years
    )
    vol_pct_5y, _ = expanding_percentile(vol_series, vol_last, years=5)
    term_fields = _term_ratio_fields(bars, settings) if market_cfg.board == TERM_BOARD else {
        "term_ratio_last": None,
        "term_ratio_change_1d_pct": None,
        "term_ratio_percentile": None,
    }
    ret_5d = _ret_over_days(bars, 5)
    vol_chg_5d = _vol_change(bars, 5)
    div_code, div_msg = detect_divergence(ret_5d, vol_pct, vol_chg_5d, settings)

    default_range = settings.default_range
    group = group_for_board(market_cfg.board)
    pv_full, bv_full = precompute_market_strategies(bars, settings, market_id, data_dir)
    series_by_range = {
        rc: build_series_payload(
            bars,
            rc,
            settings,
            group=group,
            market_id=market_id,
            data_dir=data_dir,
            precomputed_pv=pv_full,
            precomputed_bv=bv_full,
        )
        for rc in chart_range_codes(settings)
    }
    if market_id in CN_MARKET_IDS:
        _attach_margin_overlay(series_by_range, data_dir, settings)
    window_ret = 0.0
    if series_by_range.get(default_range, {}).get("underlying_return_pct"):
        vals = series_by_range[default_range]["underlying_return_pct"]
        window_ret = float(vals[-1]) if vals and vals[-1] is not None else 0.0

    market = next(m for m in load_markets() if m.id == market_id)
    as_of = bars["date"].iloc[-1].strftime("%Y-%m-%d")
    stats_by_window = build_stats_by_window(bars, vol_last, settings)
    one_m = stats_by_window.get("1M") or {}
    market_regime = classify_market_regime(vol_pct, vol_chg_5d, settings)

    return {
        "id": market_id,
        "p_v_link_ledger": "tr",
        "display_name": market.display_name,
        "timezone": market.timezone,
        "job_group": market.job_group,
        "board": market.board,
        "stale": stale,
        "source": source or str(bars["source"].iloc[-1]),
        "as_of": as_of,
        "vol_last": vol_last,
        "vol_change_1d": vol_chg_1d,
        "vol_change_1d_pct": vol_chg_1d_pct,
        "vol_change_5d": vol_chg_5d,
        "vol_percentile": vol_pct,
        "vol_percentile_5y": vol_pct_5y,
        "percentile_window_years": actual_years,
        **term_fields,
        "underlying_last": underlying_last,
        "underlying_change_1d": und_chg_1d,
        "underlying_change_1d_pct": und_chg_1d_pct,
        "underlying_return_window": window_ret,
        "underlying_return_1m": one_m.get("underlying_return"),
        "market_regime": market_regime,
        "stats_by_window": stats_by_window,
        "divergence": {"code": div_code, "message": div_msg},
        "series_by_range": series_by_range,
    }


def _narratives_of_range(payload: object) -> list:
    if not isinstance(payload, dict):
        return []
    daily = (payload.get("p_v_link") or {}).get("daily") or {}
    raw = daily.get("narrative") or []
    return list(raw) if isinstance(raw, list) else []


def _chosen_narratives(card: dict, settings: Settings) -> list:
    by_range = card.get("series_by_range") or {}
    if not isinstance(by_range, dict):
        return []
    chosen = by_range.get(settings.default_range)
    if not _narratives_of_range(chosen):
        chosen = next(
            (payload for payload in by_range.values() if _narratives_of_range(payload)),
            None,
        )
    return _narratives_of_range(chosen)


def latest_narrative(card: dict, settings: Settings) -> str | None:
    """取默认区间最后一根日线的叙事；没有序列时为空。"""
    narratives = _chosen_narratives(card, settings)
    if not narratives:
        return None
    last = narratives[-1]
    if last in (None, ""):
        return "none"
    return str(last)


def previous_named_narrative(card: dict, settings: Settings) -> str | None:
    """从倒数第二根往前找第一个非 none 叙事；没有则空。"""
    narratives = _chosen_narratives(card, settings)
    if len(narratives) < 2:
        return None
    for raw in reversed(narratives[:-1]):
        if raw in (None, "", "none"):
            continue
        return str(raw)
    return None


def rebuild_summary(data_dir: Path, settings: Settings | None = None) -> dict:
    """汇总各市场卡片。全球 Regime 只按 board=index 的卡片计数。"""
    settings = settings or load_settings()
    cards = []
    for market in load_markets():
        cache_path = data_dir / "cache" / "markets" / f"{market.id}.json"
        if cache_path.exists():
            import json

            card = json.loads(cache_path.read_text(encoding="utf-8"))
            cards.append(
                {
                    "id": card["id"],
                    "display_name": card.get("display_name", market.display_name),
                    "vol_last": card.get("vol_last"),
                    "vol_change_1d": card.get("vol_change_1d"),
                    "vol_change_1d_pct": card.get("vol_change_1d_pct"),
                    "vol_change_5d": card.get("vol_change_5d"),
                    "vol_percentile": card.get("vol_percentile"),
                    "vol_percentile_5y": card.get("vol_percentile_5y"),
                    "underlying_last": card.get("underlying_last"),
                    "underlying_change_1d": card.get("underlying_change_1d"),
                    "underlying_change_1d_pct": card.get("underlying_change_1d_pct"),
                    "as_of": card.get("as_of"),
                    "timezone": card.get("timezone"),
                    "job_group": card.get("job_group", market.job_group),
                    "board": market.board,
                    "stale": card.get("stale", False),
                    "divergence": card.get("divergence"),
                    "narrative": latest_narrative(card, settings),
                    "narrative_prev": previous_named_narrative(card, settings),
                    # 板块策略对比表直接读这里，避免每次请求解析整板的市场 cache。
                    "strategy_metrics": market_strategy_metrics(card, chart_range_codes(settings)),
                }
            )
    now_bj = datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%Y-%m-%d %H:%M:%S")
    index_cards = [c for c in cards if c.get("board") == "index"]
    regime = build_regime_payload(index_cards, settings)
    return {
        "generated_at_bj": now_bj,
        "regime_text": regime["text"],
        "regime": {
            "code": regime["code"],
            "extras": regime["extras"],
            "params": regime["params"],
        },
        "markets": cards,
    }


def write_market_cache(data_dir: Path, payload: dict) -> None:
    """原子写入 data/cache/markets/{id}.json。"""
    write_json_atomic(data_dir / "cache" / "markets" / f"{payload['id']}.json", payload)


def write_summary_cache(data_dir: Path, payload: dict) -> None:
    """原子写入 data/cache/summary.json。"""
    write_json_atomic(data_dir / "cache" / "summary.json", payload)


def _tolist_num(series: pd.Series) -> list[float | None]:
    return [None if pd.isna(v) else float(v) for v in series]


def _attach_margin_overlay(
    series_by_range: dict[str, dict],
    data_dir: Path,
    settings: Settings,
) -> None:
    """把融资比序列裁到各图表 range，写入 series payload。"""
    df = read_margin_ratio(data_dir)
    empty = {
        "margin_dates": [],
        "margin_values": [],
        "margin_source": "",
        "margin_excited_line": MARGIN_EXCITED_LINE,
    }
    if df.empty:
        for payload in series_by_range.values():
            payload.update(empty)
        return
    df = df.copy()
    df["date"] = pd.to_datetime(df["date"])
    source = str(df["source"].iloc[-1])
    for range_code, payload in series_by_range.items():
        window = slice_bars_by_range(df, range_code, settings)
        payload["margin_dates"] = [d.strftime("%Y-%m-%d") for d in window["date"]]
        payload["margin_values"] = _tolist_num(window["ratio_pct"])
        payload["margin_source"] = source
        payload["margin_excited_line"] = MARGIN_EXCITED_LINE
