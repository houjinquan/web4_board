from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class DivergenceModel(BaseModel):
    code: str
    message: str = ""


class MarketRegimeModel(BaseModel):
    vol_zone: str = "mid"
    vol_5d: str = "flat"


class RegimeModel(BaseModel):
    code: str
    extras: list[str] = Field(default_factory=list)
    params: dict[str, float | int | None] = Field(default_factory=dict)


class WindowStatsModel(BaseModel):
    vol_percentile: float | None = None
    vol_mean: float | None = None
    vol_min: float | None = None
    vol_max: float | None = None
    underlying_return: float | None = None
    actual_span: float = 0.0
    truncated: bool = False


class OhlcBlock(BaseModel):
    open: list[float | None] = Field(default_factory=list)
    high: list[float | None] = Field(default_factory=list)
    low: list[float | None] = Field(default_factory=list)
    close: list[float | None] = Field(default_factory=list)


class MarketSummaryItem(BaseModel):
    id: str
    display_name: str | None = None
    vol_last: float | None = None
    vol_change_5d: float | None = None
    vol_percentile: float | None = None
    as_of: str | None = None
    timezone: str | None = None
    job_group: str | None = None
    stale: bool = False
    divergence: DivergenceModel | None = None


class SummaryResponse(BaseModel):
    generated_at_bj: str
    regime_text: str
    regime: RegimeModel | None = None
    markets: list[MarketSummaryItem]


class MarketDetailResponse(BaseModel):
    id: str
    display_name: str
    timezone: str
    stale: bool
    source: str
    as_of: str | None
    vol_last: float | None
    vol_change_5d: float | None
    vol_percentile: float | None
    percentile_window_years: float | None
    underlying_return_window: float | None
    underlying_return_1m: float | None = None
    market_regime: MarketRegimeModel | None = None
    stats_by_window: dict[str, WindowStatsModel] = Field(default_factory=dict)
    divergence: DivergenceModel


class SeriesResponse(BaseModel):
    range: str
    dates: list[str]
    vol: list[float | None]
    underlying_return_pct: list[float | None]
    realized_vol_pct: list[float | None]
    divergence_markers: list[dict[str, Any]]
    source: str = ""
    as_of: str | None = None
    underlying_ohlc: OhlcBlock = Field(default_factory=OhlcBlock)
    vol_ohlc: OhlcBlock = Field(default_factory=OhlcBlock)
    underlying_ohlc_available: bool = False
    vol_ohlc_available: bool = False


class RefreshProgressModel(BaseModel):
    done: int = 0
    total: int = 0


class RefreshRequest(BaseModel):
    scope: Literal["all", "market"]
    market_id: str | None = None


class RefreshStatusResponse(BaseModel):
    state: str
    scope: str | None = None
    market_id: str | None = None
    progress: RefreshProgressModel = Field(default_factory=RefreshProgressModel)
    started_at_bj: str | None = None
    finished_at_bj: str | None = None
    error: str | None = None
    failed_market: str | None = None
