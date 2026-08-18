"""加载 markets.json / settings.json 为不可变 dataclass。"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = Path(__file__).resolve().parent


@dataclass(frozen=True)
class SourceSpec:
    """一条数据源：provider + 代码或 Investing slug。"""
    provider: str
    symbol: str = ""
    slug: str = ""


@dataclass(frozen=True)
class MarketConfig:
    """一对「标的 ↔ 波动率指数」及所属刷新分组（asia / us）。"""
    id: str
    display_name: str
    timezone: str
    job_group: str
    underlying: SourceSpec
    vol: SourceSpec
    vol_fallbacks: tuple[SourceSpec, ...] = ()


@dataclass(frozen=True)
class DivergenceSettings:
    """5 日收益 vs 波动率的背离阈值。"""
    down_no_panic_ret_5d: float
    down_no_panic_vol_pct_max: float
    down_no_panic_vol_change_abs_max: float
    flat_but_panic_ret_5d: float
    flat_but_panic_vol_pct_min: float
    flat_but_panic_vol_change_min: float


@dataclass(frozen=True)
class RegimeSettings:
    """全球/单市场高低分位切分点。"""
    low_percentile: float
    high_percentile: float


@dataclass(frozen=True)
class WindowSettings:
    """亚盘/美盘交易窗口；美盘可跨午夜。"""
    start: str
    end: str
    timezone: str
    cross_midnight: bool = False


@dataclass(frozen=True)
class Settings:
    """指标窗口、刷新锁路径、图表 range 对应交易日数等。"""
    percentile_years: int
    realized_vol_window: int
    vol_forward_fill_limit: int
    divergence: DivergenceSettings
    regime: RegimeSettings
    asia_window: WindowSettings
    us_window: WindowSettings
    asia_refresh_minutes: int
    us_refresh_minutes: int
    refresh_lock_path: str
    range_trading_days: dict[str, int]
    default_range: str
    backfill_years: int
    ingest_overlap_days: int
    stats_windows: dict[str, dict[str, int]]


def _parse_source(raw: dict[str, Any]) -> SourceSpec:
    return SourceSpec(
        provider=raw["provider"],
        symbol=raw.get("symbol", ""),
        slug=raw.get("slug", ""),
    )


def load_markets(config_dir: Path | None = None) -> list[MarketConfig]:
    """读取 7 对市场配置。"""
    path = (config_dir or CONFIG_DIR) / "markets.json"
    raw_list = json.loads(path.read_text(encoding="utf-8"))
    markets: list[MarketConfig] = []
    for raw in raw_list:
        vol_raw = raw["vol"]
        fallbacks = tuple(_parse_source(fb) for fb in vol_raw.get("fallbacks", []))
        markets.append(
            MarketConfig(
                id=raw["id"],
                display_name=raw["display_name"],
                timezone=raw["timezone"],
                job_group=raw["job_group"],
                underlying=_parse_source(raw["underlying"]),
                vol=_parse_source(vol_raw),
                vol_fallbacks=fallbacks,
            )
        )
    return markets


def get_market(market_id: str, config_dir: Path | None = None) -> MarketConfig:
    """按 id 取市场；未知 id 抛 KeyError。"""
    for market in load_markets(config_dir):
        if market.id == market_id:
            return market
    raise KeyError(f"Unknown market id: {market_id}")


def load_settings(config_dir: Path | None = None) -> Settings:
    """读取计算与调度参数。"""
    path = (config_dir or CONFIG_DIR) / "settings.json"
    raw = json.loads(path.read_text(encoding="utf-8"))
    div = raw["divergence"]
    reg = raw["regime"]
    asia = raw["asia_window"]
    us = raw["us_window"]
    return Settings(
        percentile_years=raw["percentile_years"],
        realized_vol_window=raw["realized_vol_window"],
        vol_forward_fill_limit=raw["vol_forward_fill_limit"],
        divergence=DivergenceSettings(
            down_no_panic_ret_5d=div["down_no_panic_ret_5d"],
            down_no_panic_vol_pct_max=div["down_no_panic_vol_pct_max"],
            down_no_panic_vol_change_abs_max=div["down_no_panic_vol_change_abs_max"],
            flat_but_panic_ret_5d=div["flat_but_panic_ret_5d"],
            flat_but_panic_vol_pct_min=div["flat_but_panic_vol_pct_min"],
            flat_but_panic_vol_change_min=div["flat_but_panic_vol_change_min"],
        ),
        regime=RegimeSettings(
            low_percentile=reg["low_percentile"],
            high_percentile=reg["high_percentile"],
        ),
        asia_window=WindowSettings(
            start=asia["start"],
            end=asia["end"],
            timezone=asia["timezone"],
            cross_midnight=asia.get("cross_midnight", False),
        ),
        us_window=WindowSettings(
            start=us["start"],
            end=us["end"],
            timezone=us["timezone"],
            cross_midnight=us.get("cross_midnight", False),
        ),
        asia_refresh_minutes=raw["asia_refresh_minutes"],
        us_refresh_minutes=raw["us_refresh_minutes"],
        refresh_lock_path=raw["refresh_lock_path"],
        range_trading_days=raw["range_trading_days"],
        default_range=raw["default_range"],
        backfill_years=raw["backfill_years"],
        ingest_overlap_days=int(raw.get("ingest_overlap_days", 5)),
        stats_windows=raw["stats_windows"],
    )
