"""宏观序列 fallback ingest → parquet → cache。"""

from __future__ import annotations

import logging
from collections.abc import Collection
from datetime import date
from pathlib import Path

import httpx
import pandas as pd

from api.refresh_mode import ingest_enabled
from config import MacroRawSeries, load_macro, load_settings
from ingest.macro_bea import fetch_bea_pce
from ingest.macro_bls import fetch_bls_series
from ingest.macro_census import fetch_census_retail
from ingest.company_cash import CAPEX_TAB_TICKERS, COMPANY_FAMILY_TICKERS, refresh_company_cash
from ingest.macro_efa import (
    FRED_NET_ISSUANCE_SAAR,
    fetch_efa_series,
    fred_saar_millions_to_quarterly_billions,
)
from ingest.macro_fred import fetch_fred_series
from ingest.macro_treasury import fetch_treasury_tenor
from ingest.macro_yahoo import fetch_yahoo_tnx
from metrics.build_macro_cache import rebuild_all_macro_cache, rebuild_macro_tab_cache
from scripts.sync_to_aliyun import maybe_auto_sync
from storage.macro_store import (
    last_macro_date,
    macro_incremental_start,
    upsert_macro_series,
)

logger = logging.getLogger(__name__)

# 利率等日度序列；通胀/就业/增长多为月/季（初请失业金为周度，归入非日度）。
MACRO_DAILY_FREQUENCIES: frozenset[str] = frozenset({"daily"})
MACRO_NON_DAILY_FREQUENCIES: frozenset[str] = frozenset(
    {"weekly", "monthly", "quarterly"}
)


def iter_raw_series(
    *,
    frequencies: Collection[str] | None = None,
) -> list[MacroRawSeries]:
    """按 frequency 过滤 raw_series；None 表示全部。"""
    series = list(load_macro().raw_series)
    if frequencies is None:
        return series
    allowed = set(frequencies)
    return [s for s in series if s.frequency in allowed]


LABOR_GROWTH_PANEL_TABS = ("labor", "growth")


def iter_raw_series_for_labor_growth_panels(*, include_daily: bool = False) -> list[MacroRawSeries]:
    """Employment + growth overview panels share one refresh scope."""
    by_id: dict[str, MacroRawSeries] = {}
    for tab in LABOR_GROWTH_PANEL_TABS:
        for series in iter_raw_series_for_tab(tab, include_daily=include_daily):
            by_id[series.id] = series
    return [by_id[rid] for rid in sorted(by_id)]


def iter_raw_series_for_tab(tab: str, *, include_daily: bool = False) -> list[MacroRawSeries]:
    """某宏观 tab 下 indicator 依赖的 raw 序列（含 compute_fallback）。默认不含日度。"""
    cfg = load_macro()
    raw_ids: set[str] = set()
    for ind in cfg.indicators:
        if ind.tab != tab:
            continue
        raw_ids.add(ind.raw)
        if ind.compute_fallback:
            raw_ids.update(ind.compute_fallback)
    by_id = {s.id: s for s in cfg.raw_series}
    series = [by_id[rid] for rid in sorted(raw_ids) if rid in by_id]
    if include_daily:
        return series
    return [item for item in series if item.frequency != "daily"]


def _ingest_raw_series_list(
    series_list: list[MacroRawSeries],
    data_dir: Path,
    *,
    ingest: bool | None = None,
    progress_cb=None,
    on_item_start=None,
    force_full: bool = False,
    progress_offset: int = 0,
    progress_total: int | None = None,
) -> None:
    settings = load_settings()
    do_ingest = ingest_enabled() if ingest is None else ingest
    n = len(series_list)
    total = progress_total if progress_total is not None else n
    if not do_ingest:
        if progress_cb and n:
            progress_cb(progress_offset + n, total)
        return
    with httpx.Client(timeout=30.0) as client:
        for i, series in enumerate(series_list):
            done_before = progress_offset + i
            if on_item_start:
                on_item_start(series, done_before, total)
            if not series.fallbacks:
                if progress_cb:
                    progress_cb(done_before + 1, total)
                continue
            start = macro_incremental_start(
                series.id,
                data_dir,
                frequency=series.frequency,
                force_full=force_full,
                settings=settings,
            )
            allow_empty_fallback = (
                force_full or last_macro_date(series.id, data_dir) is None
            )
            fetch_one_raw(
                series,
                start,
                data_dir,
                years_back=settings.backfill_years,
                allow_empty_fallback=allow_empty_fallback,
                client=client,
            )
            if progress_cb:
                progress_cb(done_before + 1, total)


def _years_from_start(start: str) -> list[int]:
    start_year = int(pd.Timestamp(start).year)
    end_year = date.today().year
    if start_year > end_year:
        return [end_year]
    return list(range(start_year, end_year + 1))


def fetch_one_provider(
    provider: str,
    symbol: str,
    start: str,
    years_back: int,
    *,
    client: httpx.Client | None = None,
) -> pd.DataFrame:
    """按 provider 拉一条序列；未知 provider 返回空表。

    years_back retained for call-site compatibility; BLS/Treasury windows
    follow year(start) … current year.
    """
    _ = years_back
    if provider == "efa":
        return fetch_efa_series(symbol, start, client=client)
    if provider == "fred":
        frame = fetch_fred_series(symbol, start, client=client)
        if symbol.upper() == FRED_NET_ISSUANCE_SAAR and not frame.empty:
            frame = frame.copy()
            frame["value"] = frame["value"].map(fred_saar_millions_to_quarterly_billions)
        return frame
    if provider == "treasury":
        years = [year for year in _years_from_start(start) if year >= 1990]
        if not years:
            years = [1990]
        return fetch_treasury_tenor(
            symbol,
            years=years,
            real=symbol.upper().startswith("DFII"),
            client=client,
        )
    if provider == "bls":
        years = _years_from_start(start)
        return fetch_bls_series(symbol, years[0], years[-1], client=client)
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
    allow_empty_fallback: bool = True,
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
            if not allow_empty_fallback:
                return pd.DataFrame(columns=["date", "value", "source"])
            continue
        upsert_macro_series(series.id, df, data_dir)
        return df
    return pd.DataFrame(columns=["date", "value", "source"])


def should_refresh_company_cash(
    *,
    frequencies: Collection[str] | None = None,
    only_ids: Collection[str] | None = None,
    tab: str | None = None,
) -> bool:
    """Company cash rides non-daily / supply / capex refresh, not daily rates."""
    if tab in {"supply", "capex"}:
        return True
    if tab:
        return False
    if frequencies is not None and not (set(frequencies) & MACRO_NON_DAILY_FREQUENCIES):
        return False
    if only_ids is not None and not any(str(item).startswith("eq_") for item in only_ids):
        return False
    return True


def refresh_company_cash_universe(
    data_dir: Path,
    *,
    ingest: bool | None = None,
    progress_cb=None,
    progress_offset: int = 0,
    progress_total: int | None = None,
    tickers: tuple[str, ...] | None = None,
) -> None:
    universe = tickers if tickers is not None else COMPANY_FAMILY_TICKERS
    do_ingest = ingest_enabled() if ingest is None else ingest
    n = len(universe)
    total = progress_total if progress_total is not None else n
    if not do_ingest:
        if progress_cb and n:
            progress_cb(progress_offset + n, total)
        return
    for i, ticker in enumerate(universe):
        try:
            refresh_company_cash(ticker, data_dir)
        except Exception as exc:
            logger.warning("company cash %s failed: %s", ticker, exc)
        if progress_cb:
            progress_cb(progress_offset + i + 1, total)


def refresh_all_macro(
    data_dir: Path,
    *,
    ingest: bool | None = None,
    progress_cb=None,
    on_item_start=None,
    force_full: bool = False,
    frequencies: Collection[str] | None = None,
    auto_sync: bool = True,
    progress_offset: int = 0,
    progress_total: int | None = None,
    only_ids: Collection[str] | None = None,
) -> None:
    """拉数（可选）并重建 macro cache；成功后 maybe_auto_sync。

    frequencies: 仅拉取这些频次（如日度利率）；None 表示全部。
    auto_sync: False 时留给调用方统一 scp（如波动率刷新顺带刷利率）。
    progress_offset / progress_total: 嵌入更大任务时的进度拼接。
    """
    settings = load_settings()
    series_list = iter_raw_series(frequencies=frequencies)
    if only_ids is not None:
        allowed = set(only_ids)
        series_list = [series for series in series_list if series.id in allowed]
    n = len(series_list)
    total = progress_total if progress_total is not None else n
    _ingest_raw_series_list(
        series_list,
        data_dir,
        ingest=ingest,
        progress_cb=progress_cb,
        on_item_start=on_item_start,
        force_full=force_full,
        progress_offset=progress_offset,
        progress_total=total,
    )
    if should_refresh_company_cash(frequencies=frequencies, only_ids=only_ids):
        refresh_company_cash_universe(
            data_dir,
            ingest=ingest,
            progress_cb=progress_cb,
            progress_offset=progress_offset + n,
            progress_total=total if progress_total is None else progress_total,
        )
    rebuild_all_macro_cache(data_dir)
    if auto_sync:
        maybe_auto_sync(data_dir)


def refresh_labor_growth_panels(
    data_dir: Path,
    *,
    ingest: bool | None = None,
    progress_cb=None,
    on_item_start=None,
    force_full: bool = False,
    auto_sync: bool = True,
) -> None:
    """Ingest and rebuild both labor and growth cache groups."""
    series_list = iter_raw_series_for_labor_growth_panels()
    total = len(series_list)

    def _progress(done: int, tot: int) -> None:
        if progress_cb:
            progress_cb(done, tot)

    _ingest_raw_series_list(
        series_list,
        data_dir,
        ingest=ingest,
        progress_cb=_progress,
        on_item_start=on_item_start,
        force_full=force_full,
        progress_total=total,
    )
    for tab in LABOR_GROWTH_PANEL_TABS:
        rebuild_macro_tab_cache(tab, data_dir)
    if auto_sync:
        maybe_auto_sync(data_dir)


def refresh_macro_tab(
    data_dir: Path,
    tab: str,
    *,
    ingest: bool | None = None,
    progress_cb=None,
    on_item_start=None,
    force_full: bool = False,
    auto_sync: bool = True,
) -> None:
    """拉取单 tab 依赖的 raw 序列并重建该 tab 的 macro cache。"""
    if tab in LABOR_GROWTH_PANEL_TABS:
        refresh_labor_growth_panels(
            data_dir,
            ingest=ingest,
            progress_cb=progress_cb,
            on_item_start=on_item_start,
            force_full=force_full,
            auto_sync=auto_sync,
        )
        return
    series_list = iter_raw_series_for_tab(tab)
    total = len(series_list)

    def _progress(done: int, tot: int) -> None:
        if progress_cb:
            progress_cb(done, tot)

    _ingest_raw_series_list(
        series_list,
        data_dir,
        ingest=ingest,
        progress_cb=_progress,
        on_item_start=on_item_start,
        force_full=force_full,
        progress_total=total,
    )
    if should_refresh_company_cash(tab=tab):
        cash_tickers = CAPEX_TAB_TICKERS if tab == "capex" else COMPANY_FAMILY_TICKERS
        refresh_company_cash_universe(
            data_dir,
            ingest=ingest,
            progress_cb=_progress,
            progress_offset=total,
            progress_total=total + len(cash_tickers),
            tickers=cash_tickers,
        )
    rebuild_macro_tab_cache(tab, data_dir)
    if auto_sync:
        maybe_auto_sync(data_dir)
