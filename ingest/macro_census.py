"""Census 零售销售兜底。v1 stub：FRED RSAFS 已覆盖主路径。"""

from __future__ import annotations

import logging

import httpx
import pandas as pd

logger = logging.getLogger(__name__)


def fetch_census_retail(
    symbol: str,
    *,
    client: httpx.Client | None = None,
) -> pd.DataFrame:
    """v1 返回空表。Census MARTS 接入留待后续；orchestrator 仍会调用本函数。"""
    _ = (symbol, client)
    logger.info("Census retail stub skipped for %s (use FRED RSAFS)", symbol)
    return pd.DataFrame(columns=["date", "value", "source"])
