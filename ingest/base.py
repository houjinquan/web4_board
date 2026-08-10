from __future__ import annotations

from dataclasses import dataclass

import pandas as pd


@dataclass
class IngestResult:
    bars: pd.DataFrame
    latest: dict | None
    source: str
    ok: bool
    error: str | None = None
