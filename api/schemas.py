"""API 请求/响应模型。"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator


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
    term_ratio_percentile: float | None = None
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
    vol_change_1d: float | None = None
    vol_change_1d_pct: float | None = None
    vol_change_5d: float | None = None
    vol_percentile: float | None = None
    vol_percentile_5y: float | None = None
    underlying_last: float | None = None
    underlying_change_1d: float | None = None
    underlying_change_1d_pct: float | None = None
    as_of: str | None = None
    timezone: str | None = None
    job_group: str | None = None
    board: str
    stale: bool = False
    divergence: DivergenceModel | None = None
    narrative: str | None = None
    narrative_prev: str | None = None


class SummaryResponse(BaseModel):
    """GET /api/summary：首页 Regime + 市场卡片。"""
    generated_at_bj: str
    regime_text: str
    regime: RegimeModel | None = None
    markets: list[MarketSummaryItem]


class MarketDetailResponse(BaseModel):
    """GET /api/markets/{id}：详情仪表盘，不含长序列。"""
    id: str
    display_name: str
    timezone: str
    stale: bool
    source: str
    as_of: str | None
    vol_last: float | None
    vol_change_1d_pct: float | None = None
    vol_change_5d: float | None
    vol_percentile: float | None
    vol_percentile_5y: float | None = None
    percentile_window_years: float | None
    term_ratio_last: float | None = None
    term_ratio_change_1d_pct: float | None = None
    term_ratio_percentile: float | None = None
    underlying_return_window: float | None
    underlying_return_1m: float | None = None
    market_regime: MarketRegimeModel | None = None
    stats_by_window: dict[str, WindowStatsModel] = Field(default_factory=dict)
    divergence: DivergenceModel


class SeriesResponse(BaseModel):
    """GET /api/markets/{id}/series：主图、K 线、融资 overlay。"""
    range: str
    dates: list[str]
    vol: list[float | None]
    underlying_volume: list[float | None] = Field(default_factory=list)
    underlying_return_pct: list[float | None]
    realized_vol_pct: list[float | None]
    atr: list[float | None] = Field(default_factory=list)
    divergence_markers: list[dict[str, Any]]
    source: str = ""
    as_of: str | None = None
    base_vol_close: list[float | None] = Field(default_factory=list)
    term_ratio: list[float | None] = Field(default_factory=list)
    term_ratio_change_pct: list[float | None] = Field(default_factory=list)
    vol_l1_pct: list[float | None] = Field(default_factory=list)
    vol_l3_pct: list[float | None] = Field(default_factory=list)
    base_vol_l1_pct: list[float | None] = Field(default_factory=list)
    base_vol_l3_pct: list[float | None] = Field(default_factory=list)
    term_ratio_l1_pct: list[float | None] = Field(default_factory=list)
    term_ratio_l3_pct: list[float | None] = Field(default_factory=list)
    term_ratio_change_l1_pct: list[float | None] = Field(default_factory=list)
    term_ratio_change_l3_pct: list[float | None] = Field(default_factory=list)
    underlying_ohlc: OhlcBlock = Field(default_factory=OhlcBlock)
    vol_ohlc: OhlcBlock = Field(default_factory=OhlcBlock)
    underlying_ohlc_available: bool = False
    vol_ohlc_available: bool = False
    margin_dates: list[str] = Field(default_factory=list)
    margin_values: list[float | None] = Field(default_factory=list)
    margin_source: str = ""
    margin_excited_line: float = 10.0
    p_v_link_markers: list[dict[str, Any]] = Field(default_factory=list)
    p_v_link_holds: list[dict[str, Any]] = Field(default_factory=list)
    p_v_link_status: dict[str, Any] = Field(default_factory=dict)
    p_v_link_daily: dict[str, Any] = Field(default_factory=dict)
    range_windows: dict[str, list[int]] = Field(default_factory=dict)
    strategy_windows: dict[str, Any] = Field(default_factory=dict)
    strategy_chart: dict[str, Any] = Field(default_factory=dict)
    mstr_close: list[float | None] = Field(default_factory=list)
    mstr_available: bool = False
    mstr_strategy_windows: dict[str, Any] = Field(default_factory=dict)


class StrategyReturnRow(BaseModel):
    id: str
    metrics: dict[str, Any] | None = None


class StrategyReturnTableResponse(BaseModel):
    """板块或期权页的策略对比表。只有指标，没有曲线和成交。"""
    board: str
    strategy: str
    range: str
    rows: list[StrategyReturnRow] = Field(default_factory=list)


class RefreshProgressModel(BaseModel):
    done: int = 0
    total: int = 0


class RefreshRequest(BaseModel):
    """POST /api/refresh：all、单个 market_id、亚盘强制组，或迟滞子集。"""
    scope: Literal["all", "market", "asia", "lagging"]
    market_id: str | None = None
    force: bool = False


class MacroRefreshRequest(BaseModel):
    """POST /api/macro/refresh：全量非日度宏观。"""
    force: bool = False


class RefreshStatusResponse(BaseModel):
    """刷新任务状态，前端轮询。"""
    state: str
    scope: str | None = None
    market_id: str | None = None
    board: str | None = None
    progress: RefreshProgressModel = Field(default_factory=RefreshProgressModel)
    started_at_bj: str | None = None
    finished_at_bj: str | None = None
    error: str | None = None
    failed_market: str | None = None
    page: str | None = None
    item_id: str | None = None
    skipped: list[str] = Field(default_factory=list)
    skipped_only: bool = False


class RefreshFailedItem(BaseModel):
    id: str
    error: str = ""


class RefreshLastResponse(BaseModel):
    """最近一次波动率刷新结果（覆盖保留）。"""
    started_at_bj: str | None = None
    finished_at_bj: str | None = None
    scope: str | None = None
    board: str | None = None
    market_id: str | None = None
    force: bool = False
    state: str | None = None
    succeeded: list[str] = Field(default_factory=list)
    failed: list[RefreshFailedItem] = Field(default_factory=list)
    skipped: list[str] = Field(default_factory=list)
    rates_succeeded: bool = False
    rates_failed: bool = False


class MacroIndicatorRow(BaseModel):
    id: str
    unit: str
    frequency: str = ""
    latest: float | None = None
    previous: float | None = None
    as_of: str | None = None
    source: str | None = None
    missing: bool = False


class MacroChartMeta(BaseModel):
    series_id: str
    role: str
    unit: str = ""
    missing: bool = False
    latest: float | None = None
    previous: float | None = None
    as_of: str | None = None
    source: str | None = None


class MacroFamilyRow(BaseModel):
    id: str
    primary_series_id: str
    unit: str
    latest: float | None = None
    previous: float | None = None
    yoy_delta: float | None = None
    yoy_pct: float | None = None
    as_of: str | None = None
    source: str | None = None
    missing: bool = False
    show_subtabs: bool = True
    ui_hidden: bool = False
    summary_as_charts: bool = False
    combo_chart: bool = False
    charts: list[MacroChartMeta] = Field(default_factory=list)


class MacroSummaryMetricRow(BaseModel):
    """利率摘要展开行：指向 family + series，供图/表共用。"""
    id: str
    family_id: str
    series_id: str
    unit: str
    latest: float | None = None
    previous: float | None = None
    as_of: str | None = None
    source: str | None = None
    missing: bool = False


class MacroGroup(BaseModel):
    id: str
    families: list[MacroFamilyRow] = Field(default_factory=list)
    indicators: list[MacroIndicatorRow] = Field(default_factory=list)
    summary_rows: list[MacroSummaryMetricRow] = Field(default_factory=list)


class MacroSummaryResponse(BaseModel):
    generated_at_bj: str
    groups: list[MacroGroup] = Field(default_factory=list)


class MacroIndicatorDetailResponse(BaseModel):
    id: str
    unit: str
    frequency: str
    latest: float | None = None
    previous: float | None = None
    as_of: str | None = None
    source: str | None = None
    missing: bool = False
    tab: str = ""
    dates: list[str] = Field(default_factory=list)
    values: list[float | None] = Field(default_factory=list)


class MacroFamilyChartDetail(BaseModel):
    series_id: str
    role: str
    unit: str = ""
    missing: bool = False
    latest: float | None = None
    previous: float | None = None
    as_of: str | None = None
    source: str | None = None
    dates: list[str] = Field(default_factory=list)
    values: list[float | None] = Field(default_factory=list)


class MacroFamilyDetailResponse(BaseModel):
    id: str
    cache_id: str = ""
    tab: str = ""
    primary_series_id: str
    unit: str
    latest: float | None = None
    previous: float | None = None
    yoy_delta: float | None = None
    yoy_pct: float | None = None
    as_of: str | None = None
    source: str | None = None
    missing: bool = False
    show_subtabs: bool = True
    ui_hidden: bool = False
    combo_chart: bool = False
    charts: list[MacroFamilyChartDetail] = Field(default_factory=list)
    footnote_keys: list[str] = Field(default_factory=list)
    capex_panel: dict | None = None


def _normalize_email(value: str) -> str:
    """小写并做最简格式校验。"""
    email = value.strip().lower()
    if "@" not in email:
        raise ValueError("invalid email")
    local, _, domain = email.partition("@")
    if not local or "." not in domain:
        raise ValueError("invalid email")
    return email


class EmailPasswordIn(BaseModel):
    email: str
    password: str

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return _normalize_email(value)

    @field_validator("password")
    @classmethod
    def password_min_length(cls, value: str) -> str:
        if len(value) < 8:
            raise ValueError("password must be at least 8 characters")
        return value


class ForgotRequest(BaseModel):
    email: str

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return _normalize_email(value)


class ResetPasswordIn(BaseModel):
    email: str
    token: str
    password: str

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return _normalize_email(value)

    @field_validator("password")
    @classmethod
    def password_min_length(cls, value: str) -> str:
        if len(value) < 8:
            raise ValueError("password must be at least 8 characters")
        return value


class UserPublic(BaseModel):
    email: str
    role: str
    email_verified: bool


class AuthTokenResponse(BaseModel):
    token: str
    user: UserPublic


class ForgotResponse(BaseModel):
    ok: bool = True
    reset_token: str | None = None


class OptionsSummaryResponse(BaseModel):
    """GET /api/options：美股期权 tab 名单。"""
    generated_at_bj: str
    default: str = "QQQ"
    tickers: list[str] = Field(default_factory=list)
    as_of: str | None = None
    missing: list[str] = Field(default_factory=list)
    option_root: str | None = None


class OptionsOasSnap(BaseModel):
    """GET /api/options/oas-snaps：综合页/首页卡片用的轻量快照。"""
    ticker: str
    missing: bool = True
    as_of: str | None = None
    price: float | None = None
    price_change_1d: float | None = None
    price_change_1d_pct: float | None = None
    atm_iv: float | None = None
    iv_change_1d_pp: float | None = None
    iv_change_1d_pct: float | None = None
    max_pain: float | None = None


class OptionsOasSnapsResponse(BaseModel):
    snaps: list[OptionsOasSnap] = Field(default_factory=list)


class OptionsSeriesResponse(BaseModel):
    """GET /api/options/{ticker}：三图序列 + 日特征 + 信号标记。"""
    ticker: str
    range: str
    dates: list[str] = Field(default_factory=list)
    ohlc: OhlcBlock = Field(default_factory=OhlcBlock)
    ohlc_available: bool = False
    volume: list[float | None] = Field(default_factory=list)
    call_oi: list[float | None] = Field(default_factory=list)
    put_oi: list[float | None] = Field(default_factory=list)
    oi_pcr: list[float | None] = Field(default_factory=list)
    vol_pcr: list[float | None] = Field(default_factory=list)
    donchian_upper: list[float | None] = Field(default_factory=list)
    donchian_lower: list[float | None] = Field(default_factory=list)
    markers: dict[str, list[dict[str, Any]]] = Field(default_factory=dict)
    daily: dict[str, Any] = Field(default_factory=dict)
    option_missing: list[bool] = Field(default_factory=list)
    source: str = ""
    as_of: str | None = None
    missing: bool = False
    range_windows: dict[str, list[int]] = Field(default_factory=dict)
    strategy_windows: dict[str, Any] = Field(default_factory=dict)
    donchian: dict[str, Any] = Field(default_factory=dict)
    turtle: dict[str, Any] = Field(default_factory=dict)
    strategy_chart: dict[str, Any] = Field(default_factory=dict)
