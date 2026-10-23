"""按市场选择数据源，写入 parquet 并重建该市场 cache。"""

from __future__ import annotations

import logging
from pathlib import Path

import pandas as pd

from config import MarketConfig, Settings, load_settings
from ingest.akshare_cn import fetch_cn_qvix_pair
from ingest.base import IngestResult, RefreshOutcome
from ingest.cboe import fetch_cboe_ohlc
from ingest.ifund import fetch_ifund_spx_vix_pair
from ingest.margin_ratio import fetch_margin_ratio
from ingest.market_labels import market_zh_underlying
from ingest.vol_indices import fetch_vol_for_market, merge_underlying_vol, rename_ohlc_prefix
from ingest.yahoo import fetch_yahoo_ohlc, fetch_yahoo_pair, fetch_yahoo_series
from metrics.build_cache import rebuild_market_cache, write_market_cache
from storage.margin_store import last_margin_date, upsert_margin_ratio
from storage.parquet_store import (
    compose_source,
    drop_underlying_bad_rows,
    heal_start,
    incremental_start,
    needs_ohlc_backfill,
    read_bars,
    underlying_bad_mask,
    upsert_bars,
)

logger = logging.getLogger(__name__)

# Re-export for callers / tests
__all__ = ["RefreshOutcome", "format_refresh_failure", "refresh_market", "fetch_market_bars"]


def format_refresh_failure(
    market_id: str,
    raw: str | None,
    *,
    empty_bars: bool = False,
) -> str:
    """把底层 error 归类成可读失败理由（超时 / 无数据 / 其它）。"""
    detail = (raw or "").strip()
    if not detail and empty_bars:
        detail = "empty bars after fetch"
    if not detail:
        detail = "unknown error"
    low = detail.lower()
    timeout_hints = (
        "timeout",
        "timed out",
        "time out",
        "read timed out",
        "connect timeout",
        "deadline exceeded",
    )
    no_data_hints = (
        "empty",
        "no rows",
        "no data",
        "all vol sources failed",
        "join empty",
        "refusing close-only",
    )
    if any(h in low for h in timeout_hints):
        kind = "超时"
    elif any(h in low for h in no_data_hints):
        kind = "无数据"
    else:
        kind = "拉取失败"
    name = market_zh_underlying(market_id)
    return f"{name}更新失败：{kind}：{detail}"


def _vol_frame_from_bars(bars: pd.DataFrame) -> pd.DataFrame:
    if bars.empty:
        return pd.DataFrame()
    cols = [c for c in bars.columns if c == "date" or c.startswith("vol_")]
    if "date" not in cols or "vol_close" not in cols:
        return pd.DataFrame()
    return bars[cols].copy()


def _finalize_underlying_vol(
    market: MarketConfig,
    underlying_df: pd.DataFrame,
    vol_bars: pd.DataFrame | None,
    vol_source: str,
    settings: Settings,
    data_dir: Path | None,
    *,
    vol_error: str | None = None,
) -> IngestResult:
    """合并标的与波动率；波动率失败时沿用本地旧值，标的仍可成功。"""
    if vol_bars is not None and not vol_bars.empty:
        merged = merge_underlying_vol(
            underlying_df,
            vol_bars,
            vol_source,
            settings.vol_forward_fill_limit,
        )
        if not merged.empty:
            latest = {
                "underlying_close": float(merged["underlying_close"].iloc[-1]),
                "vol_close": float(merged["vol_close"].iloc[-1]),
            }
            return IngestResult(
                merged, latest, str(merged["source"].iloc[-1]), True
            )

    existing = (
        read_bars(market.id, data_dir) if data_dir is not None else pd.DataFrame()
    )
    vol_existing = _vol_frame_from_bars(existing)
    if vol_existing.empty:
        return IngestResult(
            pd.DataFrame(),
            None,
            vol_source or "none",
            False,
            vol_error or "empty vol and no local history",
        )

    last_vol_src = "local"
    if "vol_source" in existing.columns and existing["vol_source"].notna().any():
        last_vol_src = str(existing["vol_source"].dropna().iloc[-1])
    degrade_source = f"local:{last_vol_src}"
    merged = merge_underlying_vol(
        underlying_df,
        vol_existing,
        degrade_source,
        settings.vol_forward_fill_limit,
    )
    last_vol = float(existing["vol_close"].dropna().iloc[-1])
    if merged.empty:
        # 增量窗口可能不含旧波动率日期，直接把最后已知波动率挂到新标的上
        merged = underlying_df.copy()
        merged["date"] = pd.to_datetime(merged["date"]).dt.normalize()
        merged["vol_close"] = last_vol
        merged["vol_source"] = degrade_source
        if "underlying_source" not in merged.columns:
            merged["underlying_source"] = "yahoo"
        merged["source"] = [
            compose_source(u_s, degrade_source, degrade_source)
            for u_s in merged["underlying_source"]
        ]
    elif merged["vol_close"].isna().any():
        merged = merged.copy()
        merged["vol_close"] = merged["vol_close"].fillna(last_vol)

    logger.warning(
        "%s波动率更新失败，已写入标的并沿用旧波动率：%s",
        market_zh_underlying(market.id),
        vol_error or "empty vol",
    )
    latest = {
        "underlying_close": float(merged["underlying_close"].iloc[-1]),
        "vol_close": float(merged["vol_close"].iloc[-1]),
    }
    return IngestResult(merged, latest, str(merged["source"].iloc[-1]), True)


def _fetch_start(
    settings: Settings,
    mode: str,
    data_dir: Path | None,
    market_id: str | None = None,
    last: pd.Timestamp | None = None,
) -> str:
    """intraday：overlap 增量；heal：短窗；backfill 或空表：全量。"""
    if mode == "heal" and data_dir is not None and market_id:
        return heal_start(data_dir, market_id, settings)
    force_full = mode == "backfill"
    ids = (market_id,) if data_dir is not None and market_id else ()
    return incremental_start(
        data_dir or Path("."),
        *ids,
        force_full=force_full,
        last=last,
        settings=settings,
    )


def fetch_market_bars(
    market: MarketConfig,
    settings: Settings,
    mode: str = "intraday",
    data_dir: Path | None = None,
) -> IngestResult:
    """按 provider 拉取一对序列。个股波动率走 Cboe；us_spx_vix 优先 iFinD，失败再 Yahoo。"""
    start = _fetch_start(settings, mode, data_dir, market.id)
    u = market.underlying
    v = market.vol

    if u.provider == "akshare":
        return fetch_cn_qvix_pair(u.symbol, v.symbol, start)

    if u.provider == "yahoo" and v.provider == "cboe":
        return _fetch_yahoo_cboe_pair(market, settings, start, data_dir)

    if u.provider == "yahoo" and v.provider == "yahoo":
        if market.id == "us_spx_vix":
            ifund = fetch_ifund_spx_vix_pair(start)
            if ifund.ok:
                return ifund
        pair = fetch_yahoo_pair(u.symbol, v.symbol, start)
        if pair.ok:
            return pair
        # vol fallback chain
        u_ohlc = fetch_yahoo_ohlc(u.symbol, start)
        if u_ohlc.empty:
            existing = (
                read_bars(market.id, data_dir)
                if data_dir is not None
                else pd.DataFrame()
            )
            if not existing.empty and not needs_ohlc_backfill(existing):
                return IngestResult(
                    pd.DataFrame(),
                    None,
                    "yahoo",
                    False,
                    "yahoo OHLC empty; refusing close-only overwrite",
                )
            u_df = fetch_yahoo_series(u.symbol, start)
            if u_df.empty:
                return pair
            underlying_df = pd.DataFrame(
                {
                    "date": u_df.index,
                    "underlying_close": u_df.values,
                    "underlying_source": "yahoo",
                }
            )
        else:
            underlying_df = rename_ohlc_prefix(u_ohlc, "underlying")
        if "underlying_source" not in underlying_df.columns:
            underlying_df["underlying_source"] = "yahoo"
        vol_result = fetch_vol_for_market(
            v.symbol, list(market.vol_fallbacks), start
        )
        return _finalize_underlying_vol(
            market,
            underlying_df,
            vol_result.bars if vol_result.ok else None,
            vol_result.source,
            settings,
            data_dir,
            vol_error=vol_result.error,
        )

    return IngestResult(
        pd.DataFrame(), None, "unknown", False, "unsupported provider combo"
    )


def _fetch_yahoo_cboe_pair(
    market: MarketConfig,
    settings: Settings,
    start: str,
    data_dir: Path | None,
) -> IngestResult:
    """标的走 Yahoo，波动率走 Cboe。start 已区分全量、增量和 heal。"""
    u_ohlc = fetch_yahoo_ohlc(market.underlying.symbol, start)
    if u_ohlc.empty:
        existing = (
            read_bars(market.id, data_dir) if data_dir is not None else pd.DataFrame()
        )
        if not existing.empty and not needs_ohlc_backfill(existing):
            return IngestResult(
                pd.DataFrame(),
                None,
                "yahoo|cboe",
                False,
                "yahoo OHLC empty; refusing close-only overwrite",
            )
        u_series = fetch_yahoo_series(market.underlying.symbol, start)
        if u_series.empty:
            return IngestResult(
                pd.DataFrame(), None, "yahoo|cboe", False, "empty underlying from yahoo"
            )
        underlying_df = pd.DataFrame(
            {
                "date": u_series.index,
                "underlying_close": u_series.values,
                "underlying_source": "yahoo",
            }
        )
    else:
        underlying_df = rename_ohlc_prefix(u_ohlc, "underlying")
        underlying_df["underlying_source"] = "yahoo"

    vol_ohlc = fetch_cboe_ohlc(market.vol.symbol, start)
    if vol_ohlc.empty:
        return _finalize_underlying_vol(
            market,
            underlying_df,
            None,
            "yahoo|cboe",
            settings,
            data_dir,
            vol_error="empty vol from cboe",
        )
    return _finalize_underlying_vol(
        market,
        underlying_df,
        rename_ohlc_prefix(vol_ohlc, "vol"),
        "cboe",
        settings,
        data_dir,
        vol_error="yahoo/cboe join empty",
    )


def _overlap_has_underlying_bad(bars: pd.DataFrame, settings: Settings) -> bool:
    if bars.empty:
        return False
    overlap = max(int(settings.ingest_overlap_days), 0)
    last = pd.Timestamp(bars["date"].max()).normalize()
    since = last - pd.Timedelta(days=overlap)
    window = bars[bars["date"] >= since]
    return bool(underlying_bad_mask(window).any())


def refresh_market(
    market: MarketConfig,
    data_dir: Path,
    settings: Settings | None = None,
    mode: str = "intraday",
) -> RefreshOutcome:
    """拉取 → upsert parquet → 写市场 cache。失败且有旧数据则标 stale。"""
    settings = settings or load_settings()
    existing = read_bars(market.id, data_dir)
    fetch_mode = mode
    zh_name = market_zh_underlying(market.id)
    if mode != "backfill" and needs_ohlc_backfill(existing):
        logger.info("%s标的OHLC不完整，改为全量回填", zh_name)
        fetch_mode = "backfill"
    result = fetch_market_bars(market, settings, mode=fetch_mode, data_dir=data_dir)
    if not result.ok or result.bars.empty:
        err = format_refresh_failure(
            market.id,
            result.error,
            empty_bars=bool(result.ok and result.bars.empty),
        )
        logger.warning("%s", err)
        if not existing.empty:
            cache = rebuild_market_cache(
                market.id,
                data_dir,
                settings,
                stale=True,
                source=str(existing["source"].iloc[-1]),
            )
            write_market_cache(data_dir, cache)
        return RefreshOutcome(False, err)

    upsert_bars(market.id, result.bars, data_dir)
    if fetch_mode != "backfill":
        after = read_bars(market.id, data_dir)
        if _overlap_has_underlying_bad(after, settings):
            logger.info("%s重叠窗口仍有标的OHLC缺口，短窗修复", zh_name)
            bf = fetch_market_bars(
                market, settings, mode="heal", data_dir=data_dir
            )
            if bf.ok and not bf.bars.empty:
                upsert_bars(market.id, bf.bars, data_dir)
                result = bf
    dropped = drop_underlying_bad_rows(market.id, data_dir)
    if dropped:
        logger.info("%s删除了%s行标的OHLC不完整记录", zh_name, dropped)
    cache = rebuild_market_cache(
        market.id,
        data_dir,
        settings,
        latest=result.latest,
        stale=False,
        source=result.source,
    )
    write_market_cache(data_dir, cache)
    return RefreshOutcome(True)


def refresh_margin_overlay(
    data_dir: Path,
    settings: Settings | None = None,
    mode: str = "intraday",
) -> bool:
    """刷新沪深融资买入/成交额 overlay（A 股详情页）。"""
    settings = settings or load_settings()
    start = _fetch_start(
        settings,
        mode,
        data_dir,
        last=last_margin_date(data_dir),
    )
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
