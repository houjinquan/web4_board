from __future__ import annotations

from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

from config import MarketConfig, Settings, load_markets, load_settings
from metrics.divergence import detect_divergence
from metrics.percentile import expanding_percentile
from metrics.realized_vol import realized_vol_annualized
from metrics.regime import build_regime_summary
from metrics.series import build_series_payload
from storage.file_lock import write_json_atomic
from storage.parquet_store import read_bars


def _ret_over_days(bars: pd.DataFrame, days: int) -> float:
    if len(bars) <= days:
        return 0.0
    return float(bars["underlying_close"].iloc[-1] / bars["underlying_close"].iloc[-1 - days] - 1.0)


def _vol_change(bars: pd.DataFrame, days: int) -> float:
    if len(bars) <= days:
        return 0.0
    return float(bars["vol_close"].iloc[-1] - bars["vol_close"].iloc[-1 - days])


def rebuild_market_cache(
    market_id: str,
    data_dir: Path,
    settings: Settings | None = None,
    latest: dict | None = None,
    stale: bool = False,
    source: str = "",
) -> dict:
    settings = settings or load_settings()
    bars = read_bars(market_id, data_dir)
    if bars.empty:
        return {
            "id": market_id,
            "stale": True,
            "source": source,
            "as_of": None,
            "vol_last": None,
            "vol_change_5d": None,
            "vol_percentile": None,
            "percentile_window_years": 0.0,
            "underlying_return_window": None,
            "divergence": {"code": "none", "message": ""},
            "series_by_range": {},
        }

    bars = bars.copy()
    bars["date"] = pd.to_datetime(bars["date"])
    vol_series = bars.set_index("date")["vol_close"]
    vol_last = float(latest["vol_close"]) if latest and latest.get("vol_close") is not None else float(vol_series.iloc[-1])
    vol_pct, actual_years = expanding_percentile(
        vol_series, vol_last, years=settings.percentile_years
    )
    ret_5d = _ret_over_days(bars, 5)
    vol_chg_5d = _vol_change(bars, 5)
    div_code, div_msg = detect_divergence(ret_5d, vol_pct, vol_chg_5d, settings)

    default_range = settings.default_range
    series_by_range = {
        rc: build_series_payload(bars, rc, settings)
        for rc in settings.range_trading_days
    }
    window_ret = 0.0
    if series_by_range.get(default_range, {}).get("underlying_return_pct"):
        vals = series_by_range[default_range]["underlying_return_pct"]
        window_ret = float(vals[-1]) if vals and vals[-1] is not None else 0.0

    market = next(m for m in load_markets() if m.id == market_id)
    as_of = bars["date"].iloc[-1].strftime("%Y-%m-%d")

    return {
        "id": market_id,
        "display_name": market.display_name,
        "timezone": market.timezone,
        "stale": stale,
        "source": source or str(bars["source"].iloc[-1]),
        "as_of": as_of,
        "vol_last": vol_last,
        "vol_change_5d": vol_chg_5d,
        "vol_percentile": vol_pct,
        "percentile_window_years": actual_years,
        "underlying_return_window": window_ret,
        "divergence": {"code": div_code, "message": div_msg},
        "series_by_range": series_by_range,
    }


def rebuild_summary(data_dir: Path, settings: Settings | None = None) -> dict:
    settings = settings or load_settings()
    cards = []
    for market in load_markets():
        cache_path = data_dir / "cache" / "markets" / f"{market.id}.json"
        if cache_path.exists():
            import json

            card = json.loads(cache_path.read_text(encoding="utf-8"))
            cards.append(
                {
                    "id": card["id"],
                    "display_name": card.get("display_name", market.display_name),
                    "vol_last": card.get("vol_last"),
                    "vol_change_5d": card.get("vol_change_5d"),
                    "vol_percentile": card.get("vol_percentile"),
                    "as_of": card.get("as_of"),
                    "timezone": card.get("timezone"),
                    "stale": card.get("stale", False),
                    "divergence": card.get("divergence"),
                }
            )
    now_bj = datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%Y-%m-%d %H:%M:%S")
    return {
        "generated_at_bj": now_bj,
        "regime_text": build_regime_summary(cards, settings),
        "markets": cards,
    }


def write_market_cache(data_dir: Path, payload: dict) -> None:
    write_json_atomic(data_dir / "cache" / "markets" / f"{payload['id']}.json", payload)


def write_summary_cache(data_dir: Path, payload: dict) -> None:
    write_json_atomic(data_dir / "cache" / "summary.json", payload)
