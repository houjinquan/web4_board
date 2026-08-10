from __future__ import annotations

from typing import Any

from pydantic import BaseModel


class DivergenceModel(BaseModel):
    code: str
    message: str


class MarketSummaryItem(BaseModel):
    id: str
    display_name: str | None = None
    vol_last: float | None = None
    vol_change_5d: float | None = None
    vol_percentile: float | None = None
    as_of: str | None = None
    timezone: str | None = None
    stale: bool = False
    divergence: DivergenceModel | None = None


class SummaryResponse(BaseModel):
    generated_at_bj: str
    regime_text: str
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
    divergence: DivergenceModel


class SeriesResponse(BaseModel):
    range: str
    dates: list[str]
    vol: list[float | None]
    underlying_return_pct: list[float | None]
    realized_vol_pct: list[float | None]
    divergence_markers: list[dict[str, Any]]
