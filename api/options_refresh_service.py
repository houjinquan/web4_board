"""期权 tab 刷新：重拉 Yahoo OHLC + 读 option parquet，写 options cache。"""

from __future__ import annotations

import json
import logging
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from metrics.options_cache import OPTION_TICKERS, default_option_root, write_options_cache
from storage.file_lock import write_json_atomic

logger = logging.getLogger(__name__)


def _now_bj() -> str:
    return datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%Y-%m-%d %H:%M:%S")


def _status_path(data_dir: Path) -> Path:
    return data_dir / "cache" / "options_refresh_status.json"


def idle_options_refresh_status() -> dict:
    return {
        "state": "idle",
        "scope": None,
        "market_id": None,
        "progress": {"done": 0, "total": 0},
        "started_at_bj": None,
        "finished_at_bj": None,
        "error": None,
        "failed_market": None,
    }


def read_options_refresh_status(data_dir: Path) -> dict:
    path = _status_path(data_dir)
    if not path.exists():
        return idle_options_refresh_status()
    return json.loads(path.read_text(encoding="utf-8"))


def write_options_refresh_status(data_dir: Path, payload: dict) -> None:
    write_json_atomic(_status_path(data_dir), payload)


def reconcile_options_refresh_status(data_dir: Path, *, lock_held: bool) -> dict:
    payload = read_options_refresh_status(data_dir)
    if payload.get("state") == "running" and not lock_held:
        idle = idle_options_refresh_status()
        write_options_refresh_status(data_dir, idle)
        return idle
    return payload


def run_options_rebuild(
    data_dir: Path,
    *,
    ticker: str | None = None,
) -> None:
    """Rebuild options cache (Yahoo OHLC + web4_option bars/signals)."""
    tickers = [ticker.upper()] if ticker else list(OPTION_TICKERS)
    started_at = _now_bj()
    write_options_refresh_status(
        data_dir,
        {
            **idle_options_refresh_status(),
            "state": "running",
            "scope": "options_ticker" if ticker else "options",
            "market_id": ticker.upper() if ticker else None,
            "progress": {"done": 0, "total": len(tickers)},
            "started_at_bj": started_at,
        },
    )
    try:
        option_root = default_option_root()
        done = 0
        for sym in tickers:
            write_options_cache(
                data_dir,
                tickers=[sym],
                option_root=option_root,
            )
            done += 1
            current = read_options_refresh_status(data_dir)
            current["progress"] = {"done": done, "total": len(tickers)}
            write_options_refresh_status(data_dir, current)

        write_options_refresh_status(
            data_dir,
            {
                **idle_options_refresh_status(),
                "state": "done",
                "scope": "options_ticker" if ticker else "options",
                "market_id": ticker.upper() if ticker else None,
                "progress": {"done": len(tickers), "total": len(tickers)},
                "started_at_bj": started_at,
                "finished_at_bj": _now_bj(),
            },
        )
    except Exception as exc:  # noqa: BLE001
        logger.exception("options rebuild failed")
        current = read_options_refresh_status(data_dir)
        write_options_refresh_status(
            data_dir,
            {
                **current,
                "state": "failed",
                "error": str(exc),
                "started_at_bj": current.get("started_at_bj") or started_at,
                "finished_at_bj": _now_bj(),
            },
        )
        raise
