"""宏观序列 fallback ingest → parquet → cache。"""

from __future__ import annotations

import logging
from datetime import date, timedelta
from pathlib import Path

import httpx
import pandas as pd

from api.auth import ingest_enabled
from config import MacroRawSeries, load_macro, load_settings
from ingest.macro_bea import fetch_bea_pce
from ingest.macro_bls import fetch_bls_series
from ingest.macro_census import fetch_census_retail
from ingest.macro_fred import fetch_fred_series
from ingest.macro_treasury import fetch_treasury_tenor
from ingest.macro_yahoo import fetch_yahoo_tnx
from metrics.build_macro_cache import rebuild_all_macro_cache
from scripts.sync_to_aliyun import maybe_auto_sync
from storage.macro_store import upsert_macro_series

logger = logging.getLogger(__name__)


def _observation_start(years: int) -> str:
    return (date.today() - timedelta(days=365 * years)).isoformat()


def _year_list(years_back: int) -> list[int]:
    end = date.today().year
    start = end - years_back
    return list(range(start, end + 1))


def fetch_one_provider(
    provider: str,
    symbol: str,
    start: str,
    years_back: int,
    *,
    client: httpx.Client | None = None,
) -> pd.DataFrame:
    """按 provider 拉一条序列；未知 provider 返回空表。"""
    if provider == "fred":
        return fetch_fred_series(symbol, start, client=client)
    if provider == "treasury":
        return fetch_treasury_tenor(
            symbol,
            years=_year_list(years_back),
            real=symbol.upper().startswith("DFII"),
            client=client,
        )
    if provider == "bls":
        end_year = date.today().year
        start_year = end_year - years_back
        return fetch_bls_series(symbol, start_year, end_year, client=client)
    if provider == "bea":
        return fetch_bea_pce(symbol, client=client)
    if provider == "census":
        return fetch_census_retail(symbol, client=client)
    if provider == "yahoo":
        return fetch_yahoo_tnx(start)
    logger.warning("Unknown macro provider: %s", provider)
    return pd.DataFrame(columns=["date", "value", "source"])


def fetch_one_raw(
    series: MacroRawSeries,
    start: str,
    data_dir: Path,
    *,
    years_back: int = 10,
    client: httpx.Client | None = None,
) -> pd.DataFrame:
    """按 fallbacks 顺序尝试；成功非空则 upsert 并返回。"""
    for src in series.fallbacks:
        try:
            df = fetch_one_provider(
                src.provider,
                src.symbol,
                start,
                years_back,
                client=client,
            )
        except Exception as exc:
            logger.warning(
                "macro %s via %s/%s failed: %s",
                series.id,
                src.provider,
                src.symbol,
                exc,
            )
            continue
        if df is None or df.empty:
            continue
        upsert_macro_series(series.id, df, data_dir)
        return df
    return pd.DataFrame(columns=["date", "value", "source"])


def refresh_all_macro(
    data_dir: Path,
    *,
    ingest: bool | None = None,
    progress_cb=None,
) -> None:
    """拉数（可选）并重建 macro cache；成功后 maybe_auto_sync。"""
    settings = load_settings()
    cfg = load_macro()
    do_ingest = ingest_enabled() if ingest is None else ingest
    start = _observation_start(settings.backfill_years)
    total = len(cfg.raw_series)
    if do_ingest:
        with httpx.Client(timeout=30.0) as client:
            for i, series in enumerate(cfg.raw_series):
                if not series.fallbacks:
                    if progress_cb:
                        progress_cb(i + 1, total)
                    continue
                fetch_one_raw(
                    series,
                    start,
                    data_dir,
                    years_back=settings.backfill_years,
                    client=client,
                )
                if progress_cb:
                    progress_cb(i + 1, total)
    rebuild_all_macro_cache(data_dir)
    maybe_auto_sync(data_dir)
