"""A 股 ETF 与 QVIX：东财 → 新浪 → Yahoo，再与 AKShare QVIX 对齐。"""

from __future__ import annotations

from datetime import date

import akshare as ak
import pandas as pd

from ingest.base import IngestResult
from ingest.yahoo import fetch_yahoo_series


def _normalize_ak_date(df: pd.DataFrame, date_col: str = "date") -> pd.DataFrame:
    out = df.copy()
    if date_col not in out.columns and "日期" in out.columns:
        date_col = "日期"
    out["date"] = pd.to_datetime(out[date_col]).dt.normalize()
    return out


def _fetch_etf_em(etf_symbol: str, start: str) -> pd.DataFrame:
    return ak.fund_etf_hist_em(
        symbol=etf_symbol,
        period="daily",
        start_date=start.replace("-", ""),
        end_date=date.today().strftime("%Y%m%d"),
        adjust="",
    )


def _fetch_etf_sina(etf_symbol: str) -> pd.DataFrame:
    prefix = "sh" if etf_symbol.startswith("5") else "sz"
    return ak.fund_etf_hist_sina(symbol=f"{prefix}{etf_symbol}")


def _fetch_etf_yahoo(etf_symbol: str, start: str) -> pd.Series:
    return fetch_yahoo_series(f"{etf_symbol}.SS", start)


def fetch_etf_history(etf_symbol: str, start: str) -> tuple[pd.DataFrame, str]:
    """返回 ETF 日线及实际用到的数据源名。"""
    errors: list[str] = []
    for name, fn in (
        ("akshare_em", lambda: _fetch_etf_em(etf_symbol, start)),
        ("akshare_sina", lambda: _fetch_etf_sina(etf_symbol)),
        ("yahoo", lambda: _fetch_etf_yahoo(etf_symbol, start)),
    ):
        try:
            raw = fn()
            if isinstance(raw, pd.Series):
                if raw.empty:
                    continue
                df = pd.DataFrame({"date": raw.index, "underlying_close": raw.values})
                return df, name
            etf = _normalize_ak_date(raw)
            rename = {}
            if "close" in etf.columns:
                rename["close"] = "underlying_close"
            elif "收盘" in etf.columns:
                rename["收盘"] = "underlying_close"
            if "open" in etf.columns:
                rename["open"] = "underlying_open"
            elif "开盘" in etf.columns:
                rename["开盘"] = "underlying_open"
            if "high" in etf.columns:
                rename["high"] = "underlying_high"
            elif "最高" in etf.columns:
                rename["最高"] = "underlying_high"
            if "low" in etf.columns:
                rename["low"] = "underlying_low"
            elif "最低" in etf.columns:
                rename["最低"] = "underlying_low"
            if "volume" in etf.columns:
                rename["volume"] = "underlying_volume"
            elif "成交量" in etf.columns:
                rename["成交量"] = "underlying_volume"
            if "underlying_close" not in rename.values():
                continue
            out = etf.rename(columns=rename)
            keep = ["date", "underlying_close"]
            for col in (
                "underlying_open",
                "underlying_high",
                "underlying_low",
                "underlying_volume",
            ):
                if col in out.columns:
                    keep.append(col)
            out = out[keep]
            out = out[out["date"] >= pd.to_datetime(start)]
            if not out.empty:
                return out, name
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{name}: {exc}")
    raise RuntimeError("; ".join(errors) or "no etf source")


def fetch_cn_qvix_pair(
    etf_symbol: str,
    qvix_fn_name: str,
    start: str,
) -> IngestResult:
    """ETF 收盘 + AKShare QVIX 函数（如 index_option_50etf_qvix）。"""
    try:
        etf, etf_source = fetch_etf_history(etf_symbol, start)
        qvix_fn = getattr(ak, qvix_fn_name)
        qvix_raw = qvix_fn()
        qvix = _normalize_ak_date(qvix_raw)
        qvix_close = "close" if "close" in qvix.columns else "close"
        if qvix_close not in qvix.columns:
            for c in qvix.columns:
                if c not in ("date", "日期"):
                    qvix_close = c
                    break
        rename = {qvix_close: "vol_close"}
        if "open" in qvix.columns:
            rename["open"] = "vol_open"
        if "high" in qvix.columns:
            rename["high"] = "vol_high"
        if "low" in qvix.columns:
            rename["low"] = "vol_low"
        qvix = qvix.rename(columns=rename)
        keep = ["date", "vol_close"]
        for col in ("vol_open", "vol_high", "vol_low"):
            if col in qvix.columns:
                keep.append(col)
        qvix = qvix[keep]
        merged = pd.merge(etf, qvix, on="date", how="inner").sort_values("date")
        merged["underlying_source"] = etf_source
        merged["vol_source"] = "akshare"
        merged["source"] = f"{etf_source}|akshare"
        latest = {
            "underlying_close": float(merged["underlying_close"].iloc[-1]),
            "vol_close": float(merged["vol_close"].iloc[-1]),
        }
        return IngestResult(merged, latest, merged["source"].iloc[-1], True)
    except Exception as exc:  # noqa: BLE001
        return IngestResult(pd.DataFrame(), None, "akshare", False, str(exc))
