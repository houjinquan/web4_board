"""加载 markets.json / settings.json 为不可变 dataclass。"""

from __future__ import annotations

import json
from dataclasses import dataclass, field, replace
from datetime import date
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
    """一对「标的 ↔ 波动率指数」、情绪板与刷新分组（asia / us）。"""
    id: str
    board: str
    display_name: str
    timezone: str
    job_group: str
    underlying: SourceSpec
    vol: SourceSpec
    vol_fallbacks: tuple[SourceSpec, ...] = ()
    history_start: str | None = None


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
class PVLinkSettings:
    """P_V_LINK：Donchian 盒子、标准 ATR、L 分位与热身。"""
    donchian_n: int
    atr_n: int
    percentile_years: int
    percentile_years_l1: int
    min_percentile_samples: int
    min_percentile_samples_l1: int
    warmup_bars: int
    min_trend_days: int
    bottom_move_atr_mult: int
    width_pct_max: float
    l1_climax: float
    l3_climax: float
    l1_build_max: float
    l3_build_max: float
    l1_hold_max: float
    l3_hold_max: float
    l1_stop_suppress_max: float
    l3_stop_suppress_max: float
    l1_stable_max: float
    l3_stable_max: float
    ls_reverse_short_slaughter: bool
    ls_reverse_up_stable: bool
    ls_reverse_dull_knife: bool


@dataclass(frozen=True)
class DonchianVariant:
    """一条唐奇安通道的窗口。"""
    n: int


@dataclass(frozen=True)
class DonchianSettings:
    """唐奇安 mid / long，与 P_V_LINK 的破沿窗口分开。"""
    mid: DonchianVariant
    long: DonchianVariant


@dataclass(frozen=True)
class TurtleVariant:
    """一条海龟的进场窗口、退出窗口和是否跳过上一笔盈利。"""
    entry_n: int
    exit_n: int
    skip_winner: bool


@dataclass(frozen=True)
class TurtleSettings:
    """海龟头寸、加仓和止损。四组文件各存一份。"""
    atr_n: int
    risk_pct: float
    add_n: float
    stop_n: float
    max_units: int
    mid: TurtleVariant
    long: TurtleVariant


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
    refresh_lock_path: str
    range_trading_days: dict[str, int]
    default_range: str
    backfill_years: int
    ingest_overlap_days: int
    ohlc_heal_lookback_days: int
    stats_windows: dict[str, dict[str, int]]
    p_v_link: PVLinkSettings


@dataclass(frozen=True)
class MacroSourceSpec:
    """宏观序列一条 fallback：provider + symbol。"""
    provider: str
    symbol: str = ""


@dataclass(frozen=True)
class MacroRawSeries:
    """一条原始宏观时间序列及其 fallback 链。"""
    id: str
    frequency: str
    fallbacks: tuple[MacroSourceSpec, ...] = ()


@dataclass(frozen=True)
class MacroIndicator:
    """看板展示指标：指向 raw 序列 + transform。"""
    id: str
    tab: str
    unit: str
    frequency: str
    transform: str
    raw: str
    hide_if_empty: bool = False
    compute_fallback: tuple[str, str] | None = None


@dataclass(frozen=True)
class MacroChartSpec:
    """族内一张图：指向 indicator id + 角色。"""
    series_id: str
    role: str


@dataclass(frozen=True)
class MacroFamily:
    """看板族：表/子 tab 一行，下挂多图。"""
    id: str
    tab: str
    primary: str
    show_subtabs: bool
    charts: tuple[MacroChartSpec, ...]
    ui_hidden: bool = False
    summary_as_charts: bool = False
    combo_chart: bool = False


@dataclass(frozen=True)
class RatesSummarySpec:
    """利率摘要表/柱图一行：序列 + 点击跳转的族。"""
    series_id: str
    family_id: str


@dataclass(frozen=True)
class MacroConfig:
    """宏观 raw 序列、展示指标与族定义。"""
    raw_series: tuple[MacroRawSeries, ...]
    indicators: tuple[MacroIndicator, ...]
    families: tuple[MacroFamily, ...]
    rates_summary: tuple[RatesSummarySpec, ...] = ()


def _parse_source(raw: dict[str, Any]) -> SourceSpec:
    return SourceSpec(
        provider=raw["provider"],
        symbol=raw.get("symbol", ""),
        slug=raw.get("slug", ""),
    )


def load_markets(config_dir: Path | None = None) -> list[MarketConfig]:
    """读取市场配置（含情绪板 board）。"""
    path = (config_dir or CONFIG_DIR) / "markets.json"
    raw_list = json.loads(path.read_text(encoding="utf-8"))
    markets: list[MarketConfig] = []
    for raw in raw_list:
        vol_raw = raw["vol"]
        fallbacks = tuple(_parse_source(fb) for fb in vol_raw.get("fallbacks", []))
        raw_history_start = raw.get("history_start")
        history_start: str | None = None
        if raw_history_start is not None:
            history_start = date.fromisoformat(str(raw_history_start)).isoformat()
        markets.append(
            MarketConfig(
                id=raw["id"],
                board=raw["board"],
                display_name=raw["display_name"],
                timezone=raw["timezone"],
                job_group=raw["job_group"],
                underlying=_parse_source(raw["underlying"]),
                vol=_parse_source(vol_raw),
                vol_fallbacks=fallbacks,
                history_start=history_start,
            )
        )
    return markets


def get_market(market_id: str, config_dir: Path | None = None) -> MarketConfig:
    """按 id 取市场；未知 id 抛 KeyError。"""
    for market in load_markets(config_dir):
        if market.id == market_id:
            return market
    raise KeyError(f"Unknown market id: {market_id}")


def _min_trend_days(raw) -> int:
    days = int(raw)
    if days < 1:
        raise ValueError(f"p_v_link.min_trend_days must be >= 1, got {days}")
    return days


def _bottom_move_atr_mult(raw) -> int:
    """bottom 五日跌幅倍数：正整数 1–20，门为比值 < -该值。"""
    if isinstance(raw, bool) or not isinstance(raw, int) or not 1 <= raw <= 20:
        raise ValueError(
            f"p_v_link.bottom_move_atr_mult must be an int in 1..20, got {raw!r}"
        )
    return raw


PV_LINK_GROUPS: tuple[str, ...] = ("index", "us_equity", "asset", "bond")


def group_for_board(board: str) -> str:
    """标普期限与指数情绪共用 index 这份参数。"""
    if board == "term":
        return "index"
    if board not in PV_LINK_GROUPS:
        raise KeyError(board)
    return board


def _pv_link_from_raw(raw: dict[str, Any]) -> PVLinkSettings:
    return PVLinkSettings(
        donchian_n=int(raw["donchian_n"]),
        atr_n=int(raw["atr_n"]),
        percentile_years=int(raw["percentile_years"]),
        percentile_years_l1=int(raw["percentile_years_l1"]),
        min_percentile_samples=int(raw["min_percentile_samples"]),
        min_percentile_samples_l1=int(raw["min_percentile_samples_l1"]),
        warmup_bars=int(raw["warmup_bars"]),
        min_trend_days=_min_trend_days(raw["min_trend_days"]),
        bottom_move_atr_mult=_bottom_move_atr_mult(raw["bottom_move_atr_mult"]),
        width_pct_max=float(raw["width_pct_max"]),
        l1_climax=float(raw["l1_climax"]),
        l3_climax=float(raw["l3_climax"]),
        l1_build_max=float(raw["l1_build_max"]),
        l3_build_max=float(raw["l3_build_max"]),
        l1_hold_max=float(raw["l1_hold_max"]),
        l3_hold_max=float(raw["l3_hold_max"]),
        l1_stop_suppress_max=float(raw["l1_stop_suppress_max"]),
        l3_stop_suppress_max=float(raw["l3_stop_suppress_max"]),
        l1_stable_max=float(raw["l1_stable_max"]),
        l3_stable_max=float(raw["l3_stable_max"]),
        ls_reverse_short_slaughter=bool(raw["ls_reverse_short_slaughter"]),
        ls_reverse_up_stable=bool(raw["ls_reverse_up_stable"]),
        ls_reverse_dull_knife=bool(raw["ls_reverse_dull_knife"]),
    )


def _window_n(value: Any, label: str) -> int:
    """策略窗口只接受 2–250 的整数。"""
    if isinstance(value, bool) or not isinstance(value, int) or not 2 <= value <= 250:
        raise ValueError(f"{label} must be an integer in 2..250, got {value!r}")
    return value


def _variant_windows(raw: dict[str, Any], label: str) -> tuple[int, int]:
    entry_n = _window_n(raw["entry_n"], f"{label}.entry_n")
    exit_n = _window_n(raw["exit_n"], f"{label}.exit_n")
    if exit_n >= entry_n:
        raise ValueError(f"{label}.exit_n must be shorter than entry_n, got {exit_n} >= {entry_n}")
    return entry_n, exit_n


def _donchian_from_raw(raw: dict[str, Any]) -> DonchianSettings:
    return DonchianSettings(
        mid=DonchianVariant(n=_window_n(raw["mid"]["n"], "mid.n")),
        long=DonchianVariant(n=_window_n(raw["long"]["n"], "long.n")),
    )


def _turtle_variant(raw: dict[str, Any], label: str) -> TurtleVariant:
    entry_n, exit_n = _variant_windows(raw, label)
    return TurtleVariant(entry_n=entry_n, exit_n=exit_n, skip_winner=bool(raw["skip_winner"]))


def _turtle_from_raw(raw: dict[str, Any]) -> TurtleSettings:
    return TurtleSettings(
        atr_n=_window_n(raw["atr_n"], "atr_n"),
        risk_pct=float(raw["risk_pct"]),
        add_n=float(raw["add_n"]),
        stop_n=float(raw["stop_n"]),
        max_units=int(raw["max_units"]),
        mid=_turtle_variant(raw["mid"], "mid"),
        long=_turtle_variant(raw["long"], "long"),
    )


def load_donchian(group: str, config_dir: Path | None = None) -> DonchianSettings:
    """读取一组唐奇安。未知组抛 KeyError，窗口非法抛 ValueError。"""
    if group not in PV_LINK_GROUPS:
        raise KeyError(group)
    path = (config_dir or CONFIG_DIR) / "donchian" / f"{group}.json"
    return _donchian_from_raw(json.loads(path.read_text(encoding="utf-8")))


def load_turtle(group: str, config_dir: Path | None = None) -> TurtleSettings:
    """读取一组海龟。未知组抛 KeyError，窗口非法抛 ValueError。"""
    if group not in PV_LINK_GROUPS:
        raise KeyError(group)
    path = (config_dir or CONFIG_DIR) / "turtle" / f"{group}.json"
    return _turtle_from_raw(json.loads(path.read_text(encoding="utf-8")))


def load_p_v_link(group: str, config_dir: Path | None = None) -> PVLinkSettings:
    """读取一组 p_v_link。未知组或缺少字段时抛 KeyError。"""
    if group not in PV_LINK_GROUPS:
        raise KeyError(group)
    path = (config_dir or CONFIG_DIR) / "p_v_link" / f"{group}.json"
    return _pv_link_from_raw(json.loads(path.read_text(encoding="utf-8")))


def settings_for_market(
    settings: Settings,
    market_id: str,
    config_dir: Path | None = None,
) -> Settings:
    """把 settings.p_v_link 换成该市场所属组的文件。"""
    market = get_market(market_id, config_dir)
    return replace(settings, p_v_link=load_p_v_link(group_for_board(market.board), config_dir))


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
        refresh_lock_path=raw["refresh_lock_path"],
        range_trading_days=raw["range_trading_days"],
        default_range=raw["default_range"],
        backfill_years=raw["backfill_years"],
        ingest_overlap_days=int(raw.get("ingest_overlap_days", 5)),
        ohlc_heal_lookback_days=int(raw.get("ohlc_heal_lookback_days", 90)),
        stats_windows=raw["stats_windows"],
        p_v_link=load_p_v_link("index", config_dir),
    )


def _parse_macro_source(raw: dict[str, Any]) -> MacroSourceSpec:
    return MacroSourceSpec(provider=raw["provider"], symbol=raw.get("symbol", ""))


def load_macro(config_dir: Path | None = None) -> MacroConfig:
    """读取宏观 raw 序列、展示指标与族配置。"""
    path = (config_dir or CONFIG_DIR) / "macro.json"
    raw = json.loads(path.read_text(encoding="utf-8"))
    raw_series = tuple(
        MacroRawSeries(
            id=item["id"],
            frequency=item["frequency"],
            fallbacks=tuple(_parse_macro_source(fb) for fb in item.get("fallbacks", [])),
        )
        for item in raw["raw_series"]
    )
    indicators: list[MacroIndicator] = []
    for item in raw["indicators"]:
        fb = item.get("compute_fallback")
        compute_fallback: tuple[str, str] | None = None
        if fb is not None:
            if len(fb) != 2:
                raise ValueError(f"compute_fallback must have 2 items: {item['id']}")
            compute_fallback = (str(fb[0]), str(fb[1]))
        indicators.append(
            MacroIndicator(
                id=item["id"],
                tab=item["tab"],
                unit=item["unit"],
                frequency=item["frequency"],
                transform=item["transform"],
                raw=item["raw"],
                hide_if_empty=bool(item.get("hide_if_empty", False)),
                compute_fallback=compute_fallback,
            )
        )
    families: list[MacroFamily] = []
    for item in raw.get("families", []):
        families.append(
            MacroFamily(
                id=item["id"],
                tab=item["tab"],
                primary=item["primary"],
                show_subtabs=bool(item.get("show_subtabs", True)),
                charts=tuple(
                    MacroChartSpec(series_id=c["series_id"], role=c["role"])
                    for c in item.get("charts", [])
                ),
                ui_hidden=bool(item.get("ui_hidden", False)),
                summary_as_charts=bool(item.get("summary_as_charts", False)),
                combo_chart=bool(item.get("combo_chart", False)),
            )
        )
    rates_summary = tuple(
        RatesSummarySpec(series_id=item["series_id"], family_id=item["family_id"])
        for item in raw.get("rates_summary", [])
    )
    return MacroConfig(
        raw_series=raw_series,
        indicators=tuple(indicators),
        families=tuple(families),
        rates_summary=rates_summary,
    )


def get_macro_indicator(indicator_id: str, config_dir: Path | None = None) -> MacroIndicator:
    """按 id 取宏观指标；未知 id 抛 KeyError。"""
    for indicator in load_macro(config_dir).indicators:
        if indicator.id == indicator_id:
            return indicator
    raise KeyError(f"Unknown macro indicator id: {indicator_id}")


def get_macro_family(family_id: str, config_dir: Path | None = None) -> MacroFamily:
    """按 id 取宏观族；未知 id 抛 KeyError。"""
    for family in load_macro(config_dir).families:
        if family.id == family_id:
            return family
    raise KeyError(f"Unknown macro family id: {family_id}")


def resolve_macro_family_id(series_or_family_id: str, config_dir: Path | None = None) -> str | None:
    """旧 indicator id 或 family id → family id；无法解析返回 None。"""
    from ingest.company_cash import COMPANY_FAMILY_TICKERS

    if series_or_family_id in COMPANY_FAMILY_TICKERS:
        return series_or_family_id
    cfg = load_macro(config_dir)
    for family in cfg.families:
        if family.id == series_or_family_id:
            return family.id
    for family in cfg.families:
        if family.primary == series_or_family_id:
            return family.id
        if any(c.series_id == series_or_family_id for c in family.charts):
            return family.id
    return None
