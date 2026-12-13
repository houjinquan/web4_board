# -*- coding: utf-8 -*-
"""Cost stress: replay the same signals under fee multiples and fill delay."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any, Iterable

from backtest.config import STRESS_SCENARIOS, BacktestConfig
from backtest.runner import run_all_markets
from config import Settings


def run_cost_stress(
    *,
    settings: Settings,
    data_dir: Path | None = None,
    market_ids: Iterable[str] | None = None,
    start: date | None = None,
    scenarios: Iterable[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Run baseline + stress scenarios; each scenario is a full ``run_all_markets`` pass."""
    out_scenarios: list[dict[str, Any]] = []
    for raw in scenarios or STRESS_SCENARIOS:
        name = str(raw.get("name") or "unnamed")
        fee_bps = float(raw.get("fee_bps", 5.0))
        delay = int(raw.get("fill_delay_bars", 0))
        cfg = BacktestConfig(fee_bps=fee_bps, fill_delay_bars=delay)
        payload = run_all_markets(
            settings=settings,
            cfg=cfg,
            data_dir=data_dir,
            market_ids=market_ids,
            start=start,
        )
        out_scenarios.append(
            {
                "name": name,
                "fee_bps": fee_bps,
                "fill_delay_bars": delay,
                "rows": payload.get("rows") or [],
                "skipped": payload.get("skipped") or [],
            }
        )
    return {
        "kind": "cost_stress",
        "scenarios": out_scenarios,
    }
