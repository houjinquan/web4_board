# -*- coding: utf-8 -*-
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class BacktestConfig:
    fee_bps: float = 5.0
    initial_equity: float = 1.0


STRATEGIES = ("short", "long", "ls", "ls_rev_all")
ATR_KINDS = ("close", "tr")
