"""北京时间自然日的刷新成功记录。宽刷新据此跳过，强制刷新不读它。"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from storage.file_lock import write_json_atomic


def today_bj() -> str:
    """Asia/Shanghai 的日历日，用来判断「当天已经成功过」。"""
    return datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%Y-%m-%d")


def _empty() -> dict:
    return {
        "boards": {},
        "markets": {},
        "macro_tabs": {},
        "options_prices": None,
        "rates": None,
    }


def _stamp_path(data_dir: Path) -> Path:
    return data_dir / "cache" / "refresh_stamps.json"


def read_stamps(data_dir: Path) -> dict:
    """读盖章文件。缺文件或坏 JSON 视为从未成功过。"""
    path = _stamp_path(data_dir)
    base = _empty()
    if not path.exists():
        return base
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return base
    if not isinstance(raw, dict):
        return base
    for key in ("boards", "markets", "macro_tabs"):
        val = raw.get(key)
        if isinstance(val, dict):
            base[key] = {str(k): str(v) for k, v in val.items() if isinstance(v, str) and v}
    for key in ("options_prices", "rates"):
        val = raw.get(key)
        if isinstance(val, str) and val:
            base[key] = val
    legacy_options = raw.get("options")
    if not base["options_prices"] and isinstance(legacy_options, str) and legacy_options:
        base["options_prices"] = legacy_options
    return base


def write_stamps(data_dir: Path, stamps: dict) -> None:
    write_json_atomic(_stamp_path(data_dir), stamps)


def _is_today(value: str | None, day: str | None = None) -> bool:
    return bool(value) and value == (day or today_bj())


def board_is_fresh(stamps: dict, board: str, day: str | None = None) -> bool:
    return _is_today((stamps.get("boards") or {}).get(board), day)


def market_is_fresh(stamps: dict, market_id: str, day: str | None = None) -> bool:
    return _is_today((stamps.get("markets") or {}).get(market_id), day)


def rates_is_fresh(stamps: dict, day: str | None = None) -> bool:
    return _is_today(stamps.get("rates"), day)


def macro_tab_is_fresh(stamps: dict, tab: str, day: str | None = None) -> bool:
    return _is_today((stamps.get("macro_tabs") or {}).get(tab), day)


def options_prices_is_fresh(stamps: dict, day: str | None = None) -> bool:
    return _is_today(stamps.get("options_prices"), day)


def remember(
    data_dir: Path,
    *,
    boards: list[str] | None = None,
    markets: list[str] | None = None,
    macro_tabs: list[str] | None = None,
    rates: bool = False,
    options_prices: bool = False,
) -> None:
    """把本次真正跑完的范围盖成今天。失败的任务不要调用。"""
    stamps = read_stamps(data_dir)
    day = today_bj()
    for board in boards or []:
        stamps["boards"][board] = day
    for market_id in markets or []:
        stamps["markets"][market_id] = day
    for tab in macro_tabs or []:
        stamps["macro_tabs"][tab] = day
    if rates:
        stamps["rates"] = day
    if options_prices:
        stamps["options_prices"] = day
    write_stamps(data_dir, stamps)


def forget_markets(data_dir: Path, market_ids: list[str]) -> None:
    """撕掉指定市场的盖章（失败重跑后需可被宽刷重试）。"""
    if not market_ids:
        return
    stamps = read_stamps(data_dir)
    markets = stamps.get("markets") or {}
    changed = False
    for market_id in market_ids:
        if market_id in markets:
            del markets[market_id]
            changed = True
    if changed:
        stamps["markets"] = markets
        write_stamps(data_dir, stamps)
