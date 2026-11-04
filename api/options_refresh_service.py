"""期权 tab 刷新：重拉 Yahoo OHLC + 读 option parquet，写 options cache。"""

from __future__ import annotations

import json
import logging
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

from api.refresh_stamps import options_prices_is_fresh, read_stamps, remember
from ingest.yahoo import fetch_yahoo_ohlc  # imported here so tests can patch this name
from metrics.options_cache import (
    default_option_root,
    option_chip_tickers,
    option_price_universe_tickers,
    write_options_cache,
)
from storage.file_lock import write_json_atomic

logger = logging.getLogger(__name__)


class OptionsPricesRefreshCancelled(Exception):
    """期权刷新在 ticker 边界响应取消。"""


def _now_bj() -> str:
    return datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%Y-%m-%d %H:%M:%S")


def _status_path(data_dir: Path) -> Path:
    return data_dir / "cache" / "options_prices_refresh_status.json"


def _last_path(data_dir: Path) -> Path:
    return data_dir / "cache" / "options_prices_refresh_last.json"


def idle_options_prices_refresh_status() -> dict:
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


def request_options_prices_refresh_cancel(data_dir: Path) -> dict:
    current = read_options_prices_refresh_status(data_dir)
    if current.get("state") != "running":
        return current
    current["cancel_requested"] = True
    write_options_prices_refresh_status(data_dir, current)
    return current


def mark_options_prices_refresh_cancelled(data_dir: Path) -> None:
    current = read_options_prices_refresh_status(data_dir)
    write_options_prices_refresh_status(
        data_dir,
        {
            **current,
            "state": "cancelled",
            "cancel_requested": False,
            "finished_at_bj": _now_bj(),
        },
    )


def raise_if_options_prices_cancelled(data_dir: Path) -> None:
    if read_options_prices_refresh_status(data_dir).get("cancel_requested"):
        raise OptionsPricesRefreshCancelled()


def read_options_prices_refresh_status(data_dir: Path) -> dict:
    path = _status_path(data_dir)
    if not path.exists():
        return idle_options_prices_refresh_status()
    return json.loads(path.read_text(encoding="utf-8"))


def write_options_prices_refresh_status(data_dir: Path, payload: dict) -> None:
    write_json_atomic(_status_path(data_dir), payload)


def reconcile_options_prices_refresh_status(data_dir: Path, *, lock_held: bool) -> dict:
    payload = read_options_prices_refresh_status(data_dir)
    if payload.get("state") == "running" and not lock_held:
        idle = idle_options_prices_refresh_status()
        write_options_prices_refresh_status(data_dir, idle)
        return idle
    return payload


def empty_options_prices_refresh_last() -> dict:
    return {
        "started_at_bj": None,
        "finished_at_bj": None,
        "scope": None,
        "market_id": None,
        "force": False,
        "state": None,
        "succeeded": [],
        "failed": [],
        "skipped": [],
    }


def read_options_prices_refresh_last(data_dir: Path) -> dict:
    path = _last_path(data_dir)
    base = empty_options_prices_refresh_last()
    if not path.exists():
        return base
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return base
    return {**base, **{key: raw[key] for key in base if key in raw}} if isinstance(raw, dict) else base


def write_options_prices_refresh_last(data_dir: Path, payload: dict) -> None:
    write_json_atomic(_last_path(data_dir), payload)


def _yahoo_seed_start(settings) -> str:
    """Calendar floor for first-time Yahoo seed (matches parquet_store backfill)."""
    years = int(getattr(settings, "backfill_years", 20) or 20)
    return (pd.Timestamp.today().normalize() - pd.Timedelta(days=365 * years)).strftime(
        "%Y-%m-%d"
    )


def _min_price_bars_for_overlap(settings) -> int:
    """Trading-day floor before overlap-only Yahoo refresh is allowed."""
    days = getattr(settings, "range_trading_days", None) or {}
    try:
        return int(days.get("10Y", 2520))
    except (TypeError, ValueError):
        return 2520


def _yahoo_price_start(frame: pd.DataFrame, settings) -> str:
    """Choose Yahoo ``start`` for an existing or empty stored frame.

    * Empty / no dates → ``backfill_years`` seed.
    * Fewer than ~10Y trading days stored → same seed (deepen short history).
    * Otherwise → ``min(Date) − 7`` calendar days (incremental overlap).
    """
    seed = _yahoo_seed_start(settings)
    if frame.empty or "Date" not in frame.columns or frame["Date"].dropna().empty:
        return seed
    dates = frame["Date"].dropna()
    if len(dates) < _min_price_bars_for_overlap(settings):
        logger.info(
            "Stored history has %s bars (<10Y floor) – Yahoo seed from %s",
            len(dates),
            seed,
        )
        return seed
    return (pd.Timestamp(dates.min()) - pd.Timedelta(days=7)).strftime("%Y-%m-%d")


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
    Short existing histories (< ``range_trading_days['10Y']`` bars) also reseed
    from that floor so chips that began as option-only rows can deepen OHLC.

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

        start = _yahoo_price_start(frame, settings)
        if frame.empty or "Date" not in frame.columns or frame["Date"].dropna().empty:
            logger.info("No stored dates for %s – seeding Yahoo from %s", sym, start)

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


def run_options_prices_rebuild(
    data_dir: Path,
    *,
    ticker: str | None = None,
    force: bool = False,
) -> None:
    """Refresh Yahoo prices and rebuild board cache over the full universe."""
    from config import load_settings  # local to avoid import-time side-effects

    chip_tickers = option_chip_tickers()
    universe_tickers = option_price_universe_tickers()
    tickers = [ticker.upper()] if ticker else universe_tickers
    if ticker is None and not force and options_prices_is_fresh(read_stamps(data_dir)):
        now = _now_bj()
        status = {
            **idle_options_prices_refresh_status(),
            "state": "done",
            "scope": "options_prices",
            "page": "options_prices",
            "skipped": ["options_prices"],
            "skipped_only": True,
            "progress": {"done": len(tickers), "total": len(tickers)},
            "started_at_bj": now,
            "finished_at_bj": now,
        }
        write_options_prices_refresh_status(data_dir, status)
        write_options_prices_refresh_last(
            data_dir,
            {
                **empty_options_prices_refresh_last(),
                "state": "done",
                "scope": "options_prices",
                "force": force,
                "skipped": ["options_prices"],
                "started_at_bj": now,
                "finished_at_bj": now,
            },
        )
        return
    started_at = _now_bj()
    prior = read_options_prices_refresh_status(data_dir)
    write_options_prices_refresh_status(
        data_dir,
        {
            **idle_options_prices_refresh_status(),
            "state": "running",
            "scope": "options_prices_ticker" if ticker else "options_prices",
            "market_id": ticker.upper() if ticker else None,
            "page": "options_prices",
            "item_id": tickers[0] if tickers else None,
            "progress": {"done": 0, "total": len(tickers)},
            "started_at_bj": started_at,
            "cancel_requested": bool(prior.get("cancel_requested")),
        },
    )
    try:
        option_root = default_option_root()
        settings = load_settings()
        succeeded: list[str] = []
        failed: list[dict[str, str]] = []
        skipped: list[str] = []
        for i, sym in enumerate(tickers):
            raise_if_options_prices_cancelled(data_dir)
            current = read_options_prices_refresh_status(data_dir)
            current["page"] = "options_prices"
            current["item_id"] = sym
            current["progress"] = {"done": i, "total": len(tickers)}
            write_options_prices_refresh_status(data_dir, current)
            price_report = refresh_option_prices(data_dir, option_root, [sym], settings)
            if sym in price_report["failed"]:
                failed.append({"id": sym, "error": "price refresh failed"})
            elif sym in price_report["ok"]:
                try:
                    write_options_cache(
                        data_dir,
                        tickers=[sym],
                        option_root=option_root,
                        settings=settings,
                        summary_tickers=chip_tickers,
                    )
                    succeeded.append(sym)
                except Exception:  # noqa: BLE001
                    logger.exception("write_options_cache failed for %s", sym)
                    failed.append({"id": sym, "error": "cache rebuild failed"})
            elif sym in price_report["skipped"]:
                logger.info("Skipped price refresh for: %s", sym)
                skipped.append(sym)

        final_state = (
            "done_with_errors"
            if failed and succeeded
            else "failed"
            if failed
            else "done"
        )
        finished_at = _now_bj()
        write_options_prices_refresh_status(
            data_dir,
            {
                **idle_options_prices_refresh_status(),
                "state": final_state,
                "scope": "options_prices_ticker" if ticker else "options_prices",
                "market_id": ticker.upper() if ticker else None,
                "page": "options_prices",
                "item_id": (
                    failed[0]["id"]
                    if failed
                    else (tickers[-1] if tickers else None)
                ),
                "progress": {"done": len(tickers), "total": len(tickers)},
                "started_at_bj": started_at,
                "finished_at_bj": finished_at,
                "error": ",".join(item["id"] for item in failed) if failed else None,
                "skipped": skipped,
            },
        )
        write_options_prices_refresh_last(
            data_dir,
            {
                **empty_options_prices_refresh_last(),
                "started_at_bj": started_at,
                "finished_at_bj": finished_at,
                "scope": "options_prices_ticker" if ticker else "options_prices",
                "market_id": ticker.upper() if ticker else None,
                "force": force,
                "state": final_state,
                "succeeded": succeeded,
                "failed": failed,
                "skipped": skipped,
            },
        )
        if final_state == "done" and ticker is None and not skipped:
            remember(data_dir, options_prices=True)
    except OptionsPricesRefreshCancelled:
        mark_options_prices_refresh_cancelled(data_dir)
        current = read_options_prices_refresh_status(data_dir)
        write_options_prices_refresh_last(
            data_dir,
            {
                **empty_options_prices_refresh_last(),
                "started_at_bj": started_at,
                "finished_at_bj": current.get("finished_at_bj"),
                "scope": "options_prices_ticker" if ticker else "options_prices",
                "market_id": ticker.upper() if ticker else None,
                "force": force,
                "state": "cancelled",
            },
        )
    except Exception as exc:  # noqa: BLE001
        logger.exception("options prices rebuild failed")
        current = read_options_prices_refresh_status(data_dir)
        if current.get("state") == "cancelled":
            return
        finished_at = _now_bj()
        write_options_prices_refresh_status(
            data_dir,
            {
                **current,
                "state": "failed",
                "error": str(exc),
                "started_at_bj": current.get("started_at_bj") or started_at,
                "finished_at_bj": finished_at,
            },
        )
        write_options_prices_refresh_last(
            data_dir,
            {
                **empty_options_prices_refresh_last(),
                "started_at_bj": started_at,
                "finished_at_bj": finished_at,
                "scope": "options_prices_ticker" if ticker else "options_prices",
                "market_id": ticker.upper() if ticker else None,
                "force": force,
                "state": "failed",
                "failed": [{"id": ticker.upper() if ticker else "options_prices", "error": str(exc)}],
            },
        )
        raise
