# -*- coding: utf-8 -*-
"""试参：已提交参数 vs 一个新值的回测对比，以及保留时写回配置。"""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from typing import Any

import pandas as pd

from backtest.config import STRATEGIES, BacktestConfig
from backtest.engine import simulate_positions
from backtest.runner import _book_for_strategy, _ohlc_lists, _settings_pair
from backtest.tune_windows import windows_from_simulation
from config import (
    CONFIG_DIR,
    PV_LINK_GROUPS,
    Settings,
    _variant_windows,
    _window_n,
    load_donchian,
    load_markets,
    load_p_v_link,
    load_settings,
    load_turtle,
)
from metrics.build_cache import (
    rebuild_market_cache,
    rebuild_summary,
    write_market_cache,
    write_summary_cache,
)
from storage.file_lock import RefreshLock, write_json_atomic
from strategy.spx_follow import compute_market_p_v_link
from strategy.tune_params import validate_tune_value


class TuneLockError(RuntimeError):
    """刷新锁占用，保留不得改配置。"""


def settings_with_overrides(settings: Settings, overrides: dict[str, int]) -> Settings:
    """把若干已校验的整数套到 p_v_link 上。空字典拒绝。"""
    if not overrides:
        raise ValueError("empty overrides")
    validated = {key: validate_tune_value(key, value) for key, value in overrides.items()}
    return replace(settings, p_v_link=replace(settings.p_v_link, **validated))


def _draft_settings(settings: Settings, parameter: str, value: int) -> Settings:
    return settings_with_overrides(settings, {parameter: value})


def _windows_for(
    bars: pd.DataFrame,
    settings: Settings,
    strategies: list[str],
    market_id: str,
) -> dict[str, dict]:
    default, all_on = _settings_pair(settings)
    opens, closes = _ohlc_lists(bars)
    need_default = any(name != "ls_rev_all" for name in strategies)
    need_all = any(name == "ls_rev_all" for name in strategies)
    full_default = (
        compute_market_p_v_link(bars, default, market_id) if need_default else None
    )
    full_all = compute_market_p_v_link(bars, all_on, market_id) if need_all else None
    cfg = BacktestConfig()
    out: dict[str, dict] = {}
    for strategy in strategies:
        full = full_all if strategy == "ls_rev_all" else full_default
        assert full is not None
        book = _book_for_strategy(strategy)
        sim = simulate_positions(
            full["dates"],
            opens,
            closes,
            full[book]["positions"],
            full["warmup"],
            fee_bps=cfg.fee_bps,
        )
        out[strategy] = windows_from_simulation(sim, settings)
    return out


def compare_tune(
    bars_by_market: dict[str, pd.DataFrame],
    *,
    settings: Settings,
    overrides: dict[str, int],
    market_ids: list[str],
    strategies: list[str],
) -> dict[str, Any]:
    draft = settings_with_overrides(settings, overrides)
    unknown = [name for name in strategies if name not in STRATEGIES]
    if unknown:
        raise ValueError(f"unknown strategy {unknown[0]!r}")
    cards: list[dict[str, Any]] = []
    for market_id in market_ids:
        bars = bars_by_market.get(market_id)
        if bars is None or bars.empty:
            for strategy in strategies:
                cards.append(
                    {
                        "market_id": market_id,
                        "strategy": strategy,
                        "error": "empty_bars",
                        "windows": None,
                    }
                )
            continue
        before = _windows_for(bars, settings, strategies, market_id)
        after = _windows_for(bars, draft, strategies, market_id)
        for strategy in strategies:
            windows = {
                code: {"before": before[strategy][code], "after": after[strategy][code]}
                for code in before[strategy]
            }
            cards.append(
                {
                    "market_id": market_id,
                    "strategy": strategy,
                    "error": None,
                    "windows": windows,
                }
            )
    return {
        "overrides": {key: int(getattr(draft.p_v_link, key)) for key in overrides},
        "committed": {key: int(getattr(settings.p_v_link, key)) for key in overrides},
        "cards": cards,
    }


def _write_settings(path: Path, raw: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(raw, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def markets_for_group(group: str, config_dir: Path | None = None) -> list:
    """一组里的市场。index 含指数板和标普期限。目录里没有 markets.json 时用项目配置。"""
    if group not in PV_LINK_GROUPS:
        raise KeyError(group)
    root = config_dir if config_dir is not None and (Path(config_dir) / "markets.json").exists() else None
    markets = load_markets(root)
    if group == "index":
        return [market for market in markets if market.board in {"index", "term"}]
    return [market for market in markets if market.board == group]


def _tune_status_path(data_dir: Path) -> Path:
    return data_dir / "cache" / "tune_status.json"


def idle_tune_status() -> dict:
    return {
        "state": "idle",
        "group": None,
        "progress": {"done": 0, "total": 0},
        "item_id": None,
        "error": None,
    }


def read_tune_status(data_dir: Path) -> dict:
    path = _tune_status_path(Path(data_dir))
    if not path.exists():
        return idle_tune_status()
    return json.loads(path.read_text(encoding="utf-8"))


def _write_tune_status(data_dir: Path, payload: dict) -> None:
    write_json_atomic(_tune_status_path(data_dir), payload)


def _commit_group(config_path: Path, data_dir: Path, overrides: dict[str, int], payloads: list[dict]) -> None:
    """全部重算成功后写组文件、市场缓存和汇总。失败时按原字节改回。"""
    original_config = config_path.read_bytes()
    cache_paths = [data_dir / "cache" / "markets" / f"{payload['id']}.json" for payload in payloads]
    original_caches = [(path, path.read_bytes() if path.exists() else None) for path in cache_paths]
    summary_path = data_dir / "cache" / "summary.json"
    original_summary = summary_path.read_bytes() if summary_path.exists() else None
    try:
        raw = json.loads(original_config.decode("utf-8"))
        raw.update(overrides)
        _write_settings(config_path, raw)
        for payload in payloads:
            write_market_cache(data_dir, payload)
        write_summary_cache(data_dir, rebuild_summary(data_dir))
    except Exception:
        config_path.write_bytes(original_config)
        for path, blob in original_caches:
            if blob is None:
                path.unlink(missing_ok=True)
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(blob)
        if original_summary is None:
            summary_path.unlink(missing_ok=True)
        else:
            summary_path.write_bytes(original_summary)
        raise


def reconcile_tune_status(data_dir: Path, *, lock_held: bool) -> dict:
    """running 但锁已释放时收成 idle，避免页面一直转圈。"""
    payload = read_tune_status(data_dir)
    if payload.get("state") == "running" and not lock_held:
        idle = idle_tune_status()
        _write_tune_status(data_dir, idle)
        return idle
    return payload


def rebuild_options_cache(data_dir: Path) -> None:
    """指数组的通道参数变了之后，用正股 OHLC 重算全部期权芯片。"""
    from metrics.options_cache import write_options_cache

    write_options_cache(Path(data_dir))


def _channel_settings(group: str, family: str, variant: str, overrides: dict[str, int], config_dir: Path | None):
    if variant not in {"mid", "long"}:
        raise ValueError(f"unknown variant {variant!r}")
    if family == "donchian":
        base = load_donchian(group, config_dir)
        updated = replace(getattr(base, variant), n=_window_n(overrides["n"], "n"))
        return replace(base, **{variant: updated})
    if family == "turtle":
        base = load_turtle(group, config_dir)
        current = getattr(base, variant)
        entry_n, exit_n = _variant_windows(
            {
                "entry_n": overrides.get("entry_n", current.entry_n),
                "exit_n": overrides.get("exit_n", current.exit_n),
            },
            variant,
        )
        updated = replace(current, entry_n=entry_n, exit_n=exit_n)
        return replace(base, **{variant: updated})
    raise ValueError(f"unknown family {family!r}")


def _window_pack(block: dict, dates: list[str]) -> dict:
    return {
        "dates": dates,
        "curve": list(block.get("curve") or []),
        "metrics": block.get("metrics") or {},
    }


def compare_channel(
    bars_by_market: dict[str, pd.DataFrame],
    *,
    group: str,
    family: str,
    variant: str,
    overrides: dict[str, int],
    market_ids: list[str],
    config_dir: Path | None = None,
) -> dict[str, Any]:
    """唐奇安或海龟只对比当前变体。窗口形状和 P_V_LINK 试参卡片一致。"""
    from metrics.series import range_window_bounds
    from metrics.window_return import build_fill_windows, build_marker_windows
    from strategy.donchian import compute_donchian
    from strategy.turtle import compute_turtle
    from strategy.tune_params import TUNE_RANGES

    if not overrides:
        raise ValueError("empty overrides")
    base = load_donchian(group, config_dir) if family == "donchian" else load_turtle(group, config_dir)
    draft = _channel_settings(group, family, variant, overrides, config_dir)
    chart = load_settings()
    cards: list[dict[str, Any]] = []
    for market_id in market_ids:
        bars = bars_by_market.get(market_id)
        if bars is None or getattr(bars, "empty", True):
            cards.append({"market_id": market_id, "strategy": variant, "error": "empty_bars", "windows": None})
            continue
        before = _channel_range_windows(
            bars, family, variant, base, chart,
            build_marker_windows, build_fill_windows, compute_donchian, compute_turtle,
            range_window_bounds, TUNE_RANGES,
        )
        after = _channel_range_windows(
            bars, family, variant, draft, chart,
            build_marker_windows, build_fill_windows, compute_donchian, compute_turtle,
            range_window_bounds, TUNE_RANGES,
        )
        cards.append({
            "market_id": market_id,
            "strategy": variant,
            "error": None,
            "windows": {code: {"before": before[code], "after": after[code]} for code in before},
        })
    return {"overrides": dict(overrides), "committed": {}, "cards": cards}


def _as_underlying(bars: pd.DataFrame) -> pd.DataFrame:
    frame = bars.copy()
    if "date" not in frame.columns:
        frame = frame.reset_index()
    if "underlying_close" not in frame.columns and "close" in frame.columns:
        frame = frame.rename(columns={
            "open": "underlying_open",
            "high": "underlying_high",
            "low": "underlying_low",
            "close": "underlying_close",
        })
    return frame


def _channel_range_windows(bars, family, variant, settings, chart, build_marker_windows, build_fill_windows, compute_donchian, compute_turtle, range_window_bounds, tune_ranges):
    frame = _as_underlying(bars)
    dates = [pd.Timestamp(value).strftime("%Y-%m-%d") for value in frame["date"]]
    close = frame["underlying_close"]
    opens = frame["underlying_open"] if "underlying_open" in frame.columns else close
    highs = frame["underlying_high"] if "underlying_high" in frame.columns else close
    lows = frame["underlying_low"] if "underlying_low" in frame.columns else close
    bounds = range_window_bounds(dates, chart)
    if family == "donchian":
        book = compute_donchian(frame, settings)[variant]
        packed = build_marker_windows(dates, close, book["markers"], bounds, "ALL")
    else:
        book = compute_turtle(frame, settings)[variant]
        packed = build_fill_windows(dates, opens, highs, lows, close, book["fills"], bounds, "ALL")
    out = {}
    for code in tune_ranges:
        pair = bounds.get(code) or [0, max(len(dates) - 1, 0)]
        start, end = int(pair[0]), int(pair[1])
        window_dates = dates[start:end + 1] if dates else []
        out[code] = _window_pack(packed.get(code) or {}, window_dates)
    return out


def run_tune_keep(
    data_dir: Path,
    group: str,
    overrides: dict[str, int],
    config_dir: Path | None = None,
    lock_held_by_caller: bool = False,
    *,
    family: str = "p_v_link",
    variant: str = "",
) -> None:
    """重算这一组的全部市场，成功后一起落盘。调用方负责刷新锁的获取和释放。"""
    if family in {"donchian", "turtle"}:
        _run_channel_keep(data_dir, group, overrides, config_dir, lock_held_by_caller, family, variant)
        return
    data_dir = Path(data_dir)
    if not lock_held_by_caller and RefreshLock(data_dir / ".refresh.lock").is_held():
        raise TuneLockError(f"refresh lock held: {data_dir / '.refresh.lock'}")
    markets = markets_for_group(group, config_dir)
    total = len(markets)
    config_path = (Path(config_dir) if config_dir is not None else CONFIG_DIR) / "p_v_link" / f"{group}.json"
    draft = settings_with_overrides(
        replace(load_settings(), p_v_link=load_p_v_link(group, config_dir)),
        overrides,
    )
    written = {key: int(getattr(draft.p_v_link, key)) for key in overrides}
    _write_tune_status(
        data_dir,
        {
            "state": "running",
            "group": group,
            "progress": {"done": 0, "total": total},
            "item_id": None,
            "error": None,
        },
    )
    payloads: list[dict] = []
    try:
        for done, market in enumerate(markets):
            _write_tune_status(
                data_dir,
                {
                    "state": "running",
                    "group": group,
                    "progress": {"done": done, "total": total},
                    "item_id": market.id,
                    "error": None,
                },
            )
            payloads.append(rebuild_market_cache(market.id, data_dir, draft, bind_group=False))
        _commit_group(config_path, data_dir, written, payloads)
    except Exception as exc:
        _write_tune_status(
            data_dir,
            {
                "state": "failed",
                "group": group,
                "progress": {"done": len(payloads), "total": total},
                "item_id": None,
                "error": str(exc),
            },
        )
        raise
    _write_tune_status(
        data_dir,
        {
            "state": "done",
            "group": group,
            "progress": {"done": total, "total": total},
            "item_id": markets[-1].id if markets else None,
            "error": None,
        },
    )


def _status(data_dir: Path, group: str, state: str, done: int, total: int, item_id, error) -> None:
    _write_tune_status(
        data_dir,
        {
            "state": state,
            "group": group,
            "progress": {"done": done, "total": total},
            "item_id": item_id,
            "error": error,
        },
    )


def _run_channel_keep(data_dir, group, overrides, config_dir, lock_held_by_caller, family, variant) -> None:
    """只改当前变体。指数组写完市场缓存后重建期权。失败时把配置改回去。"""
    data_dir = Path(data_dir)
    if not overrides:
        raise ValueError("empty overrides")
    if not lock_held_by_caller and RefreshLock(data_dir / ".refresh.lock").is_held():
        raise TuneLockError(f"refresh lock held: {data_dir / '.refresh.lock'}")
    root = Path(config_dir) if config_dir is not None else CONFIG_DIR
    path = root / family / f"{group}.json"
    original = path.read_bytes()
    raw = json.loads(original.decode("utf-8"))
    block = dict(raw[variant])
    if family == "donchian":
        block["n"] = _window_n(overrides["n"], "n")
    else:
        entry_n, exit_n = _variant_windows(
            {
                "entry_n": overrides.get("entry_n", block["entry_n"]),
                "exit_n": overrides.get("exit_n", block["exit_n"]),
            },
            variant,
        )
        block["entry_n"] = entry_n
        block["exit_n"] = exit_n
    raw[variant] = block
    markets = markets_for_group(group, config_dir)
    total = len(markets)
    _status(data_dir, group, "running", 0, total, None, None)
    payloads: list[dict] = []
    cache_paths = [data_dir / "cache" / "markets" / f"{market.id}.json" for market in markets]
    original_caches = [(item, item.read_bytes() if item.exists() else None) for item in cache_paths]
    summary_path = data_dir / "cache" / "summary.json"
    original_summary = summary_path.read_bytes() if summary_path.exists() else None
    options_dir = data_dir / "cache" / "options"
    original_options = (
        [(item, item.read_bytes()) for item in options_dir.glob("*.json")] if group == "index" and options_dir.exists() else []
    )
    try:
        _write_settings(path, raw)
        for done, market in enumerate(markets):
            _status(data_dir, group, "running", done, total, market.id, None)
            payloads.append(rebuild_market_cache(market.id, data_dir, load_settings(), bind_group=True))
        for payload in payloads:
            write_market_cache(data_dir, payload)
        write_summary_cache(data_dir, rebuild_summary(data_dir))
        if group == "index":
            rebuild_options_cache(data_dir)
    except Exception as exc:
        path.write_bytes(original)
        for item, blob in original_caches:
            if blob is None:
                item.unlink(missing_ok=True)
            else:
                item.parent.mkdir(parents=True, exist_ok=True)
                item.write_bytes(blob)
        if original_summary is None:
            summary_path.unlink(missing_ok=True)
        else:
            summary_path.write_bytes(original_summary)
        if group == "index":
            kept = {item.name for item, _blob in original_options}
            for item, blob in original_options:
                item.parent.mkdir(parents=True, exist_ok=True)
                item.write_bytes(blob)
            if options_dir.exists():
                for item in options_dir.glob("*.json"):
                    if item.name not in kept:
                        item.unlink()
        _status(data_dir, group, "failed", len(payloads), total, None, str(exc))
        raise
    _status(data_dir, group, "done", total, total, markets[-1].id if markets else None, None)
