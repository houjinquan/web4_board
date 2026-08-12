from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from config import Settings, load_markets, load_settings
from ingest.orchestrator import refresh_market
from metrics.build_cache import rebuild_summary, write_summary_cache
from storage.file_lock import write_json_atomic


def _now_bj() -> str:
    return datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%Y-%m-%d %H:%M:%S")


def _status_path(data_dir: Path) -> Path:
    return data_dir / "cache" / "refresh_status.json"


def idle_refresh_status() -> dict:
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


def read_refresh_status(data_dir: Path) -> dict:
    path = _status_path(data_dir)
    if not path.exists():
        return idle_refresh_status()
    return json.loads(path.read_text(encoding="utf-8"))


def write_refresh_status(data_dir: Path, payload: dict) -> None:
    write_json_atomic(_status_path(data_dir), payload)


def run_refresh_all(data_dir: Path, settings: Settings | None = None) -> None:
    settings = settings or load_settings()
    markets = load_markets()
    total = len(markets)
    write_refresh_status(
        data_dir,
        {
            **idle_refresh_status(),
            "state": "running",
            "scope": "all",
            "progress": {"done": 0, "total": total},
            "started_at_bj": _now_bj(),
        },
    )
    done = 0
    for market in markets:
        ok = refresh_market(market, data_dir, settings, mode="intraday")
        if not ok:
            write_refresh_status(
                data_dir,
                {
                    **read_refresh_status(data_dir),
                    "state": "failed",
                    "failed_market": market.id,
                    "error": f"refresh failed for {market.id}",
                    "finished_at_bj": _now_bj(),
                },
            )
            raise RuntimeError(f"refresh failed for {market.id}")
        done += 1
        current = read_refresh_status(data_dir)
        current["progress"] = {"done": done, "total": total}
        write_refresh_status(data_dir, current)
    write_summary_cache(data_dir, rebuild_summary(data_dir, settings))
    write_refresh_status(
        data_dir,
        {
            **read_refresh_status(data_dir),
            "state": "done",
            "finished_at_bj": _now_bj(),
        },
    )


def run_refresh_market(market_id: str, data_dir: Path, settings: Settings | None = None) -> None:
    settings = settings or load_settings()
    market = next((m for m in load_markets() if m.id == market_id), None)
    if market is None:
        raise ValueError(f"unknown market_id: {market_id}")
    write_refresh_status(
        data_dir,
        {
            **idle_refresh_status(),
            "state": "running",
            "scope": "market",
            "market_id": market_id,
            "progress": {"done": 0, "total": 1},
            "started_at_bj": _now_bj(),
        },
    )
    ok = refresh_market(market, data_dir, settings, mode="intraday")
    if not ok:
        write_refresh_status(
            data_dir,
            {
                **read_refresh_status(data_dir),
                "state": "failed",
                "failed_market": market_id,
                "error": f"refresh failed for {market_id}",
                "finished_at_bj": _now_bj(),
            },
        )
        raise RuntimeError(f"refresh failed for {market_id}")
    write_refresh_status(
        data_dir,
        {
            **read_refresh_status(data_dir),
            "progress": {"done": 1, "total": 1},
        },
    )
    write_summary_cache(data_dir, rebuild_summary(data_dir, settings))
    write_refresh_status(
        data_dir,
        {
            **read_refresh_status(data_dir),
            "state": "done",
            "finished_at_bj": _now_bj(),
        },
    )
