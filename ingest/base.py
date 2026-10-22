"""各数据源统一返回结构。"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd


@dataclass
class IngestResult:
    """bars：日线 DataFrame；latest：盘中最新价；ok 为 False 时看 error。"""
    bars: pd.DataFrame
    latest: dict | None
    source: str
    ok: bool
    error: str | None = None


@dataclass
class RefreshOutcome:
    """refresh_market 结果；__bool__ 与 ok 一致，便于现有 if/assert。"""
    ok: bool
    error: str | None = None

    def __bool__(self) -> bool:
        return self.ok
