"""刷新日志用的市场中文简称（zh-CN marketNames.underlying）。"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from config import PROJECT_ROOT


@lru_cache(maxsize=1)
def _zh_underlying_map() -> dict[str, str]:
    path = PROJECT_ROOT / "web" / "i18n" / "zh-CN.json"
    pack = json.loads(path.read_text(encoding="utf-8"))
    names = pack.get("marketNames") or {}
    out: dict[str, str] = {}
    for market_id, payload in names.items():
        if isinstance(payload, dict):
            label = str(payload.get("underlying") or "").strip()
            if label:
                out[market_id] = label
    return out


def market_zh_underlying(market_id: str) -> str:
    """简体标的名，如「国企指数」；缺失时回退 market_id。"""
    return _zh_underlying_map().get(market_id, market_id)
