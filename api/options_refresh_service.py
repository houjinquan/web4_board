"""期权 tab 刷新：重拉 Yahoo OHLC + 读 option parquet，写 options cache。"""

from __future__ import annotations

import json
import logging
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

from api.refresh_stamps import options_is_fresh, read_stamps, remember
from ingest.yahoo import fetch_yahoo_ohlc  # imported here so tests can patch this name
from metrics.options_cache import (
    default_option_root,
    option_chip_tickers,
    web4_option_path,
    write_options_cache,
)
from storage.file_lock import write_json_atomic

logger = logging.getLogger(__name__)


def _run_oas_daily_update(ticker: str, *, root: Path):
    """Import web4_option OAS pipeline while option packages are on the path."""
    from ingest.oas_daily.pipeline import run_oas_daily_update  # noqa: WPS433

    return run_oas_daily_update(ticker=ticker, root=root)


def _best_effort_oas_daily_update(option_root: Path, ticker: str) -> None:
    """Upsert OAS Daily for one ticker; never raises to the refresh caller."""
    try:
        with web4_option_path(option_root):
            result = _run_oas_daily_update(
                ticker,
                root=option_root / "data" / "oas_daily",
            )
        if getattr(result, "status", None) != "ok":
            logger.warning(
                "OAS Daily update non-ok for %s: %s",
                ticker,
                getattr(result, "error", None),
            )
    except Exception:  # noqa: BLE001 — best-effort; must not fail options refresh
        logger.exception("OAS Daily update failed for %s", ticker)


class OptionsRefreshCancelled(Exception):
    """期权刷新在 ticker 边界响应取消。"""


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
        "page": None,
        "item_id": None,
        "skipped": [],
        "skipped_only": False,
        "cancel_requested": False,
    }


def request_options_refresh_cancel(data_dir: Path) -> dict:
    current = read_options_refresh_status(data_dir)
    if current.get("state") != "running":
        return current
    current["cancel_requested"] = True
    write_options_refresh_status(data_dir, current)
    return current


def mark_options_refresh_cancelled(data_dir: Path) -> None:
    current = read_options_refresh_status(data_dir)
    write_options_refresh_status(
        data_dir,
        {
            **current,
            "state": "cancelled",
            "cancel_requested": False,
            "finished_at_bj": _now_bj(),
        },
    )


def raise_if_options_cancelled(data_dir: Path) -> None:
    if read_options_refresh_status(data_dir).get("cancel_requested"):
        raise OptionsRefreshCancelled()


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


def _yahoo_seed_start(settings) -> str:
    """Calendar floor for first-time Yahoo seed (matches parquet_store backfill)."""
    years = int(getattr(settings, "backfill_years", 20) or 20)
    return (pd.Timestamp.today().normalize() - pd.Timedelta(days=365 * years)).strftime(
        "%Y-%m-%d"
    )


def refresh_option_prices(
    data_dir: Path,
    option_root: Path,
    tickers: list[str],
    settings,
) -> dict:
    """Fetch Yahoo OHLC and upsert price columns for each ticker.

    Returns ``{"ok": [...], "failed": [...], "skipped": [...]}``.

    * ok      – prices written (overlap refresh or empty-store seed).
    * failed  – Yahoo returned empty or raised; parquet bytes unchanged on raise;
                empty Yahoo on seed leaves no close rows.
    * skipped – only when ``read_stored_frame`` raises (unexpected IO/import).

    Empty / absent parquet no longer skips: Yahoo is called from
    ``settings.backfill_years`` and ``upsert_price_columns`` creates the file.

    ``option_root / "data"`` is the parquet data directory.
    Python packages (storage.option_store) are always loaded from
    ``default_option_root()`` via :func:`metrics.options_cache.web4_option_path`
    so that board and option package namespaces don't collide.
    """
    from metrics.options_cache import web4_option_path  # local import avoids circular deps

    pkg_root = default_option_root()
    option_data_root = Path(option_root) / "data"

    ok: list[str] = []
    failed: list[str] = []
    skipped: list[str] = []

    for sym in tickers:
        # ------------------------------------------------------------------ #
        # 1. Read stored frame – seed when absent/empty; skip only on error   #
        # ------------------------------------------------------------------ #
        try:
            with web4_option_path(pkg_root):
                from storage.option_store import read_stored_frame  # noqa: PLC0415
                frame = read_stored_frame(sym, option_data_root)
        except Exception:  # noqa: BLE001
            logger.warning("read_stored_frame failed for %s – skipped", sym, exc_info=True)
            skipped.append(sym)
            continue

        if frame.empty or "Date" not in frame.columns or frame["Date"].dropna().empty:
            start = _yahoo_seed_start(settings)
            logger.info("No stored dates for %s – seeding Yahoo from %s", sym, start)
        else:
            start = (
                pd.Timestamp(frame["Date"].min()) - pd.Timedelta(days=7)
            ).strftime("%Y-%m-%d")

        # ------------------------------------------------------------------ #
        # 2. Fetch Yahoo OHLC                                                  #
        # ------------------------------------------------------------------ #
        try:
            yahoo = fetch_yahoo_ohlc(sym, start=start)
        except Exception:  # noqa: BLE001
            logger.warning("Yahoo fetch failed for %s – failed", sym, exc_info=True)
            failed.append(sym)
            continue

        if yahoo.empty:
            logger.warning("Yahoo returned empty DataFrame for %s – failed", sym)
            failed.append(sym)
            continue

        # ------------------------------------------------------------------ #
        # 3. Upsert price columns                                              #
        # ------------------------------------------------------------------ #
        prices = yahoo.reset_index()
        # The index name from _normalize_yahoo_ohlc is "date" (lowercase)
        prices = prices.rename(columns={"date": "Date", "Datetime": "Date"})

        try:
            with web4_option_path(pkg_root):
                from storage.option_store import upsert_price_columns  # noqa: PLC0415
                upsert_price_columns(sym, prices, option_data_root)
            ok.append(sym)
            logger.info("Prices written for %s", sym)
        except Exception:  # noqa: BLE001
            logger.exception("upsert_price_columns failed for %s – failed", sym)
            failed.append(sym)

    return {"ok": ok, "failed": failed, "skipped": skipped}


def run_options_rebuild(
    data_dir: Path,
    *,
    ticker: str | None = None,
    force: bool = False,
) -> None:
    """Rebuild options cache (Yahoo OHLC + web4_option bars/signals)."""
    from config import load_settings  # local to avoid import-time side-effects

    chip_tickers = option_chip_tickers()
    tickers = [ticker.upper()] if ticker else chip_tickers
    if ticker is None and not force and options_is_fresh(read_stamps(data_dir)):
        write_options_refresh_status(
            data_dir,
            {
                **idle_options_refresh_status(),
                "state": "done",
                "scope": "options",
                "page": "options",
                "skipped": ["options"],
                "skipped_only": True,
                "progress": {"done": len(tickers), "total": len(tickers)},
                "started_at_bj": _now_bj(),
                "finished_at_bj": _now_bj(),
            },
        )
        return
    started_at = _now_bj()
    prior = read_options_refresh_status(data_dir)
    write_options_refresh_status(
        data_dir,
        {
            **idle_options_refresh_status(),
            "state": "running",
            "scope": "options_ticker" if ticker else "options",
            "market_id": ticker.upper() if ticker else None,
            "page": "options",
            "item_id": tickers[0] if tickers else None,
            "progress": {"done": 0, "total": len(tickers)},
            "started_at_bj": started_at,
            "cancel_requested": bool(prior.get("cancel_requested")),
        },
    )
    try:
        option_root = default_option_root()
        settings = load_settings()
        failed_tickers: list[str] = []
        for i, sym in enumerate(tickers):
            raise_if_options_cancelled(data_dir)
            current = read_options_refresh_status(data_dir)
            current["page"] = "options"
            current["item_id"] = sym
            current["progress"] = {"done": i, "total": len(tickers)}
            write_options_refresh_status(data_dir, current)
            price_report = refresh_option_prices(data_dir, option_root, [sym], settings)
            if sym in price_report["failed"]:
                failed_tickers.append(sym)
            elif sym in price_report["ok"]:
                try:
                    write_options_cache(
                        data_dir,
                        tickers=[sym],
                        option_root=option_root,
                        settings=settings,
                        summary_tickers=chip_tickers,
                    )
                except Exception:  # noqa: BLE001
                    logger.exception("write_options_cache failed for %s", sym)
                    failed_tickers.append(sym)
            elif sym in price_report["skipped"]:
                logger.info("Skipped price refresh for: %s", sym)
            try:
                _best_effort_oas_daily_update(option_root, sym)
            except Exception:  # noqa: BLE001 — never fail options refresh on OAS
                logger.exception("OAS Daily update escaped for %s", sym)

        final_state = "failed" if failed_tickers else "done"
        write_options_refresh_status(
            data_dir,
            {
                **idle_options_refresh_status(),
                "state": final_state,
                "scope": "options_ticker" if ticker else "options",
                "market_id": ticker.upper() if ticker else None,
                "page": "options",
                "item_id": (
                    failed_tickers[0]
                    if failed_tickers
                    else (tickers[-1] if tickers else None)
                ),
                "progress": {"done": len(tickers), "total": len(tickers)},
                "started_at_bj": started_at,
                "finished_at_bj": _now_bj(),
                "error": ",".join(failed_tickers) if failed_tickers else None,
            },
        )
        if final_state == "done" and ticker is None:
            remember(data_dir, options=True)
    except OptionsRefreshCancelled:
        mark_options_refresh_cancelled(data_dir)
    except Exception as exc:  # noqa: BLE001
        logger.exception("options rebuild failed")
        current = read_options_refresh_status(data_dir)
        if current.get("state") == "cancelled":
            return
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
