"""按市场选择数据源，写入 parquet 并重建该市场 cache。"""

from __future__ import annotations

import logging
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from config import MarketConfig, Settings, load_settings
from ingest.akshare_cn import fetch_cn_qvix_pair
from ingest.base import IngestResult
from ingest.ifund import fetch_ifund_spx_vix_pair
from ingest.margin_ratio import fetch_margin_ratio
from ingest.vol_indices import fetch_vol_for_market, merge_underlying_vol
from ingest.yahoo import fetch_yahoo_pair, fetch_yahoo_series
from metrics.build_cache import rebuild_market_cache, write_market_cache
from storage.margin_store import upsert_margin_ratio
from storage.parquet_store import read_bars, upsert_bars

logger = logging.getLogger(__name__)


def _start_date(settings: Settings, mode: str) -> str:
    """backfill 拉多年；intraday 只拉近 30 天再与存量合并。"""
    if mode == "backfill":
        return (date.today() - timedelta(days=365 * settings.backfill_years)).isoformat()
    return (date.today() - timedelta(days=30)).isoformat()


def fetch_market_bars(
    market: MarketConfig, settings: Settings, mode: str = "intraday"
) -> IngestResult:
    """按 provider 拉取一对序列。us_spx_vix 优先 iFinD，失败再 Yahoo。"""
    start = _start_date(settings, mode)
    u = market.underlying
    v = market.vol

    if u.provider == "akshare":
        return fetch_cn_qvix_pair(u.symbol, v.symbol, start)

    if u.provider == "yahoo" and v.provider == "yahoo":
        if market.id == "us_spx_vix":
            ifund = fetch_ifund_spx_vix_pair(start)
            if ifund.ok:
                return ifund
        pair = fetch_yahoo_pair(u.symbol, v.symbol, start)
        if pair.ok:
            return pair
        # vol fallback chain
        u_df = fetch_yahoo_series(u.symbol, start)
        if u_df.empty:
            return pair
        underlying_df = pd.DataFrame(
            {"date": u_df.index, "underlying_close": u_df.values}
        )
        vol_result = fetch_vol_for_market(
            v.symbol, list(market.vol_fallbacks), start
        )
        if not vol_result.ok:
            return vol_result
        merged = merge_underlying_vol(
            underlying_df,
            vol_result.bars,
            vol_result.source,
            settings.vol_forward_fill_limit,
        )
        latest = {
            "underlying_close": float(merged["underlying_close"].iloc[-1]),
            "vol_close": float(merged["vol_close"].iloc[-1]),
        }
        return IngestResult(merged, latest, vol_result.source, True)

    return IngestResult(
        pd.DataFrame(), None, "unknown", False, "unsupported provider combo"
    )


def refresh_market(
    market: MarketConfig,
    data_dir: Path,
    settings: Settings | None = None,
    mode: str = "intraday",
) -> bool:
    """拉取 → upsert parquet → 写市场 cache。失败且有旧数据则标 stale。"""
    settings = settings or load_settings()
    existing = read_bars(market.id, data_dir)
    result = fetch_market_bars(market, settings, mode=mode)
    if not result.ok or result.bars.empty:
        logger.warning("refresh failed for %s: %s", market.id, result.error)
        if not existing.empty:
            cache = rebuild_market_cache(
                market.id,
                data_dir,
                settings,
                stale=True,
                source=str(existing["source"].iloc[-1]),
            )
            write_market_cache(data_dir, cache)
        return False

    if mode == "intraday" and not existing.empty:
        new_dates = set(pd.to_datetime(result.bars["date"]).dt.normalize())
        last_existing = pd.to_datetime(existing["date"].max())
        incoming = result.bars.copy()
        incoming["date"] = pd.to_datetime(incoming["date"]).dt.normalize()
        to_append = incoming[incoming["date"] > last_existing]
        if to_append.empty:
            # intraday latest only
            cache = rebuild_market_cache(
                market.id,
                data_dir,
                settings,
                latest=result.latest,
                stale=False,
                source=result.source,
            )
            write_market_cache(data_dir, cache)
            return True
        upsert_bars(market.id, to_append, data_dir)
    else:
        upsert_bars(market.id, result.bars, data_dir)

    cache = rebuild_market_cache(
        market.id,
        data_dir,
        settings,
        latest=result.latest,
        stale=False,
        source=result.source,
    )
    write_market_cache(data_dir, cache)
    return True


def refresh_margin_overlay(
    data_dir: Path,
    settings: Settings | None = None,
    mode: str = "intraday",
) -> bool:
    """刷新沪深融资买入/成交额 overlay（A 股详情页）。"""
    settings = settings or load_settings()
    start = _start_date(settings, mode)
    df = fetch_margin_ratio(start)
    if df.empty:
        logger.warning("margin overlay fetch empty")
        return False
    upsert_margin_ratio(df, data_dir)
    return True


def maybe_refresh_margin_for_group(
    job_group: str,
    data_dir: Path,
    settings: Settings,
    mode: str,
) -> None:
    """仅亚盘分组刷新时顺带拉融资比。"""
    if job_group != "asia":
        return
    refresh_margin_overlay(data_dir, settings, mode=mode)
