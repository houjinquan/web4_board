# -*- coding: utf-8 -*-
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class BacktestConfig:
    fee_bps: float = 5.0
    initial_equity: float = 1.0
    fill_delay_bars: int = 0


STRATEGIES = ("short", "long", "ls", "ls_rev_all")

# Cost stress: same signals, harsher execution. Board curves stay on baseline.
STRESS_SCENARIOS: tuple[dict[str, float | int | str], ...] = (
    {"name": "baseline", "fee_bps": 5.0, "fill_delay_bars": 0},
    {"name": "fee_2x", "fee_bps": 10.0, "fill_delay_bars": 0},
    {"name": "fee_3x", "fee_bps": 15.0, "fill_delay_bars": 0},
    {"name": "delay_1", "fee_bps": 5.0, "fill_delay_bars": 1},
)
