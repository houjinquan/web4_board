from __future__ import annotations

from datetime import date, timedelta

import akshare as ak
import pandas as pd

from ingest.base import IngestResult


def _normalize_ak_date(df: pd.DataFrame, date_col: str = "date") -> pd.DataFrame:
    out = df.copy()
    if date_col not in out.columns and "日期" in out.columns:
        date_col = "日期"
    out["date"] = pd.to_datetime(out[date_col]).dt.normalize()
    return out


def fetch_cn_qvix_pair(
    etf_symbol: str,
    qvix_fn_name: str,
    start: str,
) -> IngestResult:
    try:
        etf_raw = ak.fund_etf_hist_em(
            symbol=etf_symbol,
            period="daily",
            start_date=start.replace("-", ""),
            end_date=date.today().strftime("%Y%m%d"),
            adjust="",
        )
        qvix_fn = getattr(ak, qvix_fn_name)
        qvix_raw = qvix_fn()

        etf = _normalize_ak_date(etf_raw)
        qvix = _normalize_ak_date(qvix_raw)
        close_col = "close" if "close" in etf.columns else "收盘"
        qvix_close = "close" if "close" in qvix.columns else "close"
        if qvix_close not in qvix.columns:
            for c in qvix.columns:
                if c not in ("date", "日期"):
                    qvix_close = c
                    break

        etf = etf.rename(columns={close_col: "underlying_close"})[
            ["date", "underlying_close"]
        ]
        qvix = qvix.rename(columns={qvix_close: "vol_close"})[["date", "vol_close"]]
        merged = pd.merge(etf, qvix, on="date", how="inner").sort_values("date")
        merged["source"] = "akshare"
        latest = {
            "underlying_close": float(merged["underlying_close"].iloc[-1]),
            "vol_close": float(merged["vol_close"].iloc[-1]),
        }
        return IngestResult(merged, latest, "akshare", True)
    except Exception as exc:  # noqa: BLE001
        return IngestResult(pd.DataFrame(), None, "akshare", False, str(exc))
