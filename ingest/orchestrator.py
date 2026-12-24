"""按市场选择数据源，写入 parquet 并重建该市场 cache。"""

from __future__ import annotations

import logging
from pathlib import Path

import pandas as pd

from config import MarketConfig, Settings, load_settings
from ingest.akshare_cn import fetch_cn_qvix_pair
from ingest.base import IngestResult, RefreshOutcome
from ingest.cboe import fetch_cboe_ohlc
from ingest.margin_ratio import fetch_margin_ratio
from ingest.market_labels import market_zh_underlying
from ingest.vol_indices import (
    fetch_vol_chain,
    fill_vol_date_gaps,
    merge_underlying_vol,
    rename_ohlc_prefix,
)
from ingest.yahoo import fetch_yahoo_ohlc, fetch_yahoo_pair, fetch_yahoo_series
from metrics.build_cache import rebuild_market_cache, write_market_cache
from storage.margin_store import last_margin_date, upsert_margin_ratio
from storage.parquet_store import (
    compose_source,
    drop_unconfirmed_vol_clones,
    drop_underlying_bad_rows,
    heal_start,
    incremental_start,
    needs_ohlc_backfill,
    read_bars,
    underlying_bad_mask,
    replace_bars,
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


def _underlying_ahead_of_merged(
    underlying_df: pd.DataFrame, merged: pd.DataFrame
) -> bool:
    """标的最新交易日晚于 P+V 齐全合并结果 → 波动率缺末日。"""
    if underlying_df.empty or merged.empty:
        return False
    u_last = pd.to_datetime(underlying_df["date"]).max()
    m_last = pd.to_datetime(merged["date"]).max()
    return pd.Timestamp(u_last).normalize() > pd.Timestamp(m_last).normalize()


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
    """合并标的与波动率。

    齐全日写入 bars；缺波动率末日时 **不** 用昨日 vol 回填，返回 ok=False
    （仍可带上已齐全的 bars 供 upsert）。禁止把最后已知 vol 挂到新标的日。
    """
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
            if _underlying_ahead_of_merged(underlying_df, merged):
                err = vol_error or "vol missing latest underlying day"
                logger.warning(
                    "%s波动率缺标的最新日，不回填昨日vol：%s",
                    market_zh_underlying(market.id),
                    err,
                )
                return IngestResult(
                    merged, latest, str(merged["source"].iloc[-1]), False, err
                )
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
    # 只用本地已有 vol 日合并；merge 层禁止 trailing-ffill，不会造「今日+旧vol」
    merged = merge_underlying_vol(
        underlying_df,
        vol_existing,
        degrade_source,
        settings.vol_forward_fill_limit,
    )
    err = vol_error or "empty vol"
    logger.warning(
        "%s波动率更新失败，不回填昨日vol：%s",
        market_zh_underlying(market.id),
        err,
    )
    if merged.empty:
        return IngestResult(
            pd.DataFrame(),
            None,
            degrade_source,
            False,
            err,
        )
    latest = {
        "underlying_close": float(merged["underlying_close"].iloc[-1]),
        "vol_close": float(merged["vol_close"].iloc[-1]),
    }
    return IngestResult(
        merged, latest, str(merged["source"].iloc[-1]), False, err
    )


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
    ids = (market_id,) if market_id and (force_full or data_dir is not None) else ()
    return incremental_start(
        data_dir or Path("."),
        *ids,
        force_full=force_full,
        last=last,
        settings=settings,
    )


def _fetch_yahoo_underlying(
    market: MarketConfig,
    start: str,
    data_dir: Path | None,
    *,
    refuse_label: str,
) -> IngestResult | pd.DataFrame:
    """拉 Yahoo 标的 OHLC；失败时返回 IngestResult，成功返回 underlying DataFrame。"""
    u_ohlc = fetch_yahoo_ohlc(market.underlying.symbol, start)
    if not u_ohlc.empty:
        underlying_df = rename_ohlc_prefix(u_ohlc, "underlying")
        underlying_df["underlying_source"] = "yahoo"
        return underlying_df
    existing = (
        read_bars(market.id, data_dir) if data_dir is not None else pd.DataFrame()
    )
    if not existing.empty and not needs_ohlc_backfill(existing):
        return IngestResult(
            pd.DataFrame(),
            None,
            refuse_label,
            False,
            "yahoo OHLC empty; refusing close-only overwrite",
        )
    u_series = fetch_yahoo_series(market.underlying.symbol, start)
    if u_series.empty:
        return IngestResult(
            pd.DataFrame(),
            None,
            refuse_label,
            False,
            "empty underlying from yahoo",
        )
    return pd.DataFrame(
        {
            "date": u_series.index,
            "underlying_close": u_series.values,
            "underlying_source": "yahoo",
        }
    )


def fetch_market_bars(
    market: MarketConfig,
    settings: Settings,
    mode: str = "intraday",
    data_dir: Path | None = None,
) -> IngestResult:
    """按 provider 拉取一对序列。Yahoo 波动率可走 Cboe/Investing 兜底。"""
    start = _fetch_start(settings, mode, data_dir, market.id)
    u = market.underlying
    v = market.vol

    if u.provider == "akshare":
        return fetch_cn_qvix_pair(u.symbol, v.symbol, start)

    if u.provider == "yahoo" and v.provider in ("cboe", "investing", "market_ref"):
        # 走主源+fallbacks 链，使 markets.json 里的 Yahoo 兜底生效，并共用 OHLC 卫生门
        return _fetch_yahoo_vol_chain_pair(market, settings, start, data_dir)

    if u.provider == "yahoo" and v.provider == "yahoo":
        pair = fetch_yahoo_pair(u.symbol, v.symbol, start)
        if pair.ok:
            return pair
        # Yahoo 配对失败（常见：波动率空）→ 标的仍 Yahoo，波动率走主源+兜底链
        return _fetch_yahoo_vol_chain_pair(
            market, settings, start, data_dir, pair_error=pair.error
        )

    return IngestResult(
        pd.DataFrame(), None, "unknown", False, "unsupported provider combo"
    )


def _vol_bars_from_market_ref(
    ref_market_id: str,
    data_dir: Path | None,
    start: str,
) -> IngestResult:
    """复用另一市场 parquet 里的 vol_* 列（follower 画 leader 波动率）。"""
    if data_dir is None:
        return IngestResult(
            pd.DataFrame(),
            None,
            f"market_ref:{ref_market_id}",
            False,
            "market_ref requires data_dir",
        )
    ref = read_bars(ref_market_id, data_dir)
    if ref.empty:
        return IngestResult(
            pd.DataFrame(),
            None,
            f"market_ref:{ref_market_id}",
            False,
            f"missing {ref_market_id} bars for market_ref vol",
        )
    cols = [c for c in ref.columns if c == "date" or c.startswith("vol_")]
    if "vol_close" not in cols:
        return IngestResult(
            pd.DataFrame(),
            None,
            f"market_ref:{ref_market_id}",
            False,
            f"{ref_market_id} has no vol_close",
        )
    bars = ref[cols].copy()
    bars["date"] = pd.to_datetime(bars["date"]).dt.normalize()
    cutoff = pd.Timestamp(start).normalize()
    bars = bars[bars["date"] >= cutoff]
    if "vol_source" not in bars.columns:
        bars["vol_source"] = f"market_ref:{ref_market_id}"
    else:
        bars["vol_source"] = bars["vol_source"].fillna(f"market_ref:{ref_market_id}")
    bars = bars.dropna(subset=["vol_close"])
    if bars.empty:
        return IngestResult(
            pd.DataFrame(),
            None,
            f"market_ref:{ref_market_id}",
            False,
            f"{ref_market_id} vol empty after start={start}",
        )
    return IngestResult(bars.reset_index(drop=True), None, f"market_ref:{ref_market_id}", True)


def _fetch_yahoo_vol_chain_pair(
    market: MarketConfig,
    settings: Settings,
    start: str,
    data_dir: Path | None,
    *,
    pair_error: str | None = None,
) -> IngestResult:
    """标的 Yahoo；波动率按 vol 主源 + fallbacks（Yahoo/Cboe/Investing/market_ref）。"""
    underlying = _fetch_yahoo_underlying(
        market, start, data_dir, refuse_label="yahoo"
    )
    if isinstance(underlying, IngestResult):
        if not underlying.ok and pair_error:
            return IngestResult(
                pd.DataFrame(), None, "yahoo", False, pair_error
            )
        return underlying
    if market.vol.provider == "market_ref":
        vol_result = _vol_bars_from_market_ref(market.vol.symbol, data_dir, start)
    else:
        vol_result = fetch_vol_chain(market.vol, market.vol_fallbacks, start)
    vol_bars = vol_result.bars if vol_result.ok else None
    vol_source = vol_result.source
    if (
        vol_bars is not None
        and not vol_bars.empty
        and market.vol_fallbacks
        and market.vol.provider != "market_ref"
    ):
        vol_bars, vol_source = fill_vol_date_gaps(
            vol_bars,
            vol_source,
            market.vol_fallbacks,
            start,
            underlying["date"],
        )
    return _finalize_underlying_vol(
        market,
        underlying,
        vol_bars if vol_bars is not None and not vol_bars.empty else None,
        vol_source,
        settings,
        data_dir,
        vol_error=vol_result.error or pair_error,
    )


def _fetch_yahoo_cboe_pair(
    market: MarketConfig,
    settings: Settings,
    start: str,
    data_dir: Path | None,
) -> IngestResult:
    """标的走 Yahoo，波动率走 Cboe。start 已区分全量、增量和 heal。"""
    underlying = _fetch_yahoo_underlying(
        market, start, data_dir, refuse_label="yahoo|cboe"
    )
    if isinstance(underlying, IngestResult):
        return underlying

    vol_ohlc = fetch_cboe_ohlc(market.vol.symbol, start)
    if vol_ohlc.empty:
        return _finalize_underlying_vol(
            market,
            underlying,
            None,
            "yahoo|cboe",
            settings,
            data_dir,
            vol_error="empty vol from cboe",
        )
    return _finalize_underlying_vol(
        market,
        underlying,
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
    if result.bars is None or result.bars.empty:
        err = format_refresh_failure(
            market.id,
            result.error,
            empty_bars=True,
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

    # 即使 ok=False（缺末日 vol），仍写入已齐全的 P+V 日，并清掉未确认的 vol 克隆日
    confirmed = set(pd.to_datetime(result.bars["date"]).dt.normalize())
    # Full backfill overwrites parquet so adjusted underliers never mix with raw history.
    if fetch_mode == "backfill":
        replace_bars(market.id, result.bars, data_dir)
    else:
        upsert_bars(market.id, result.bars, data_dir)
    if fetch_mode != "backfill" and result.ok:
        after = read_bars(market.id, data_dir)
        if _overlap_has_underlying_bad(after, settings):
            logger.info("%s重叠窗口仍有标的OHLC缺口，短窗修复", zh_name)
            bf = fetch_market_bars(
                market, settings, mode="heal", data_dir=data_dir
            )
            if bf.bars is not None and not bf.bars.empty:
                confirmed |= set(pd.to_datetime(bf.bars["date"]).dt.normalize())
                upsert_bars(market.id, bf.bars, data_dir)
                if bf.ok:
                    result = bf
    dropped = drop_underlying_bad_rows(market.id, data_dir)
    if dropped:
        logger.info("%s删除了%s行标的OHLC不完整记录", zh_name, dropped)
    purged = drop_unconfirmed_vol_clones(market.id, data_dir, confirmed)
    if purged:
        logger.info("%s删除了%s行未确认的波动率克隆日", zh_name, purged)

    if not result.ok:
        err = format_refresh_failure(market.id, result.error, empty_bars=False)
        logger.warning("%s", err)
        cache = rebuild_market_cache(
            market.id,
            data_dir,
            settings,
            latest=result.latest,
            stale=True,
            source=result.source,
        )
        write_market_cache(data_dir, cache)
        return RefreshOutcome(False, err)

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
