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
    PROJECT_ROOT,
    PV_LINK_GROUPS,
    Settings,
    load_markets,
    load_p_v_link,
    load_settings,
)
from ingest.inverse_etf import INVERSE_LEG_PAIRS
from metrics.build_cache import (
    rebuild_market_cache,
    rebuild_summary,
    write_market_cache,
    write_summary_cache,
)
from storage.file_lock import RefreshLock, write_json_atomic
from strategy.inverse_leg import INVERSE_LEG_BOOKS, simulate_inverse_leg_result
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
    data_dir: Path | None = None,
) -> dict[str, dict]:
    default, all_on = _settings_pair(settings)
    opens, closes = _ohlc_lists(bars)
    need_default = any(name != "ls_rev_all" for name in strategies)
    need_all = any(name == "ls_rev_all" for name in strategies)
    full_default = (
        compute_market_p_v_link(bars, default, market_id, data_dir) if need_default else None
    )
    full_all = compute_market_p_v_link(bars, all_on, market_id, data_dir) if need_all else None
    cfg = BacktestConfig()
    root = data_dir or (PROJECT_ROOT / "data")
    out: dict[str, dict] = {}
    for strategy in strategies:
        full = full_all if strategy == "ls_rev_all" else full_default
        assert full is not None
        book = _book_for_strategy(strategy)
        if market_id in INVERSE_LEG_PAIRS and book in INVERSE_LEG_BOOKS:
            sim = simulate_inverse_leg_result(
                full=full,
                book=book,
                market_id=market_id,
                opens=opens,
                closes=closes,
                data_dir=root,
                fee_bps=cfg.fee_bps,
            )
        else:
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
    data_dir: Path | None = None,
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
        before = _windows_for(bars, settings, strategies, market_id, data_dir)
        after = _windows_for(bars, draft, strategies, market_id, data_dir)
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


def run_tune_keep(
    data_dir: Path,
    group: str,
    overrides: dict[str, int],
    config_dir: Path | None = None,
    lock_held_by_caller: bool = False,
) -> None:
    """重算这一组的全部市场，成功后一起落盘。调用方负责刷新锁的获取和释放。"""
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
