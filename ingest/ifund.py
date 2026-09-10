"""同花顺 iFinD：本机登录后拉 SPX/VIX 与沪深融资比。阿里云不要 import iFinDPy。"""

from __future__ import annotations

import logging
import os
from contextlib import contextmanager
from datetime import date
from typing import Any, Iterator

import pandas as pd

from ingest.base import IngestResult

logger = logging.getLogger(__name__)

USER_ENV = "WEB4_IFUND_USER"
PASSWORD_ENV = "WEB4_IFUND_PASSWORD"

SPX_CODE = "SPX.GI"
VIX_CODE = "VIX.HM"
SPX_INDS = (
    "ths_open_price_index;ths_high_price_index;ths_low_index;"
    "ths_close_price_index;ths_vol_index;ths_trans_amt_index"
)
SPX_PARAMS = ";;;;;"
VIX_INDS = "open_price;high_price;low_price;close_price;vol;amt"
VIX_PARAMS = "0,BB;0,BB;0,BB;0,BB;1;BB"
MARGIN_CODES = "000001.SH,399106.SZ"
MARGIN_INDS = "ths_trans_amt_index;ths_margin_trading_sell_amt_index"
MARGIN_PARAMS = ";"

CN_MARKET_IDS = frozenset({"cn_50etf_qvix", "cn_300etf_qvix"})
MARGIN_EXCITED_LINE = 10.0


def ifund_credentials() -> tuple[str, str] | None:
    """读取 WEB4_IFUND_USER / PASSWORD；未配置返回 None（走 Yahoo/AKShare）。"""
    user = os.environ.get(USER_ENV, "").strip()
    password = os.environ.get(PASSWORD_ENV, "").strip()
    if not user or not password:
        return None
    return user, password


def _pick_col(df: pd.DataFrame, *names: str) -> str | None:
    lower = {str(c).lower(): c for c in df.columns}
    for name in names:
        if name in df.columns:
            return name
        if name.lower() in lower:
            return lower[name.lower()]
    return None


def _as_dataframe(raw: Any) -> pd.DataFrame:
    if raw is None:
        return pd.DataFrame()
    errorcode = getattr(raw, "errorcode", None)
    if errorcode not in (None, 0, -201):
        errmsg = getattr(raw, "errmsg", errorcode)
        raise RuntimeError(f"iFinD error {errorcode}: {errmsg}")
    data = getattr(raw, "data", raw)
    if isinstance(data, pd.DataFrame):
        return data
    if isinstance(data, dict) and "tables" in data:
        tables = data["tables"]
        if isinstance(tables, pd.DataFrame):
            return tables
    return pd.DataFrame(data)


def ohlc_frame_from_ifund(raw: pd.DataFrame) -> pd.DataFrame:
    """把 THS_DS 宽表规范成 date/open/high/low/close[/volume]。"""
    empty_cols = ["date", "open", "high", "low", "close", "volume"]
    if raw is None or raw.empty:
        return pd.DataFrame(columns=empty_cols)
    df = raw.copy()
    date_col = _pick_col(df, "time", "date", "thstime")
    open_col = _pick_col(df, "ths_open_price_index", "open_price", "open", "开盘价")
    high_col = _pick_col(df, "ths_high_price_index", "high_price", "high", "最高价")
    low_col = _pick_col(df, "ths_low_index", "ths_low_price_index", "low_price", "low", "最低价")
    close_col = _pick_col(
        df, "ths_close_price_index", "close_price", "close", "收盘价"
    )
    vol_col = _pick_col(df, "ths_vol_index", "vol", "volume", "成交量")
    if date_col is None or close_col is None:
        return pd.DataFrame(columns=empty_cols)
    out = pd.DataFrame(
        {
            "date": pd.to_datetime(df[date_col]).dt.normalize(),
            "open": pd.to_numeric(df[open_col], errors="coerce") if open_col else pd.NA,
            "high": pd.to_numeric(df[high_col], errors="coerce") if high_col else pd.NA,
            "low": pd.to_numeric(df[low_col], errors="coerce") if low_col else pd.NA,
            "close": pd.to_numeric(df[close_col], errors="coerce"),
            "volume": pd.to_numeric(df[vol_col], errors="coerce") if vol_col else pd.NA,
        }
    )
    return out.dropna(subset=["close"]).sort_values("date").reset_index(drop=True)


def margin_ratio_from_ifund_frame(raw: pd.DataFrame) -> pd.DataFrame:
    """上证+深证融资买入额 / 成交额，得到日度 ratio_pct。"""
    if raw is None or raw.empty:
        return pd.DataFrame(columns=["date", "ratio_pct", "source"])
    df = raw.copy()
    date_col = _pick_col(df, "time", "date", "thstime")
    buy_col = _pick_col(
        df,
        "ths_margin_trading_sell_amt_index",
        "融资买入额",
        "ths_margin_trading_buy_amt_index",
    )
    amt_col = _pick_col(df, "ths_trans_amt_index", "成交额", "成交额(元)")
    if date_col is None or buy_col is None or amt_col is None:
        return pd.DataFrame(columns=["date", "ratio_pct", "source"])
    work = pd.DataFrame(
        {
            "date": pd.to_datetime(df[date_col]).dt.normalize(),
            "buy": pd.to_numeric(df[buy_col], errors="coerce"),
            "amount": pd.to_numeric(df[amt_col], errors="coerce"),
        }
    )
    grouped = work.groupby("date", as_index=False).sum(numeric_only=True)
    grouped = grouped[grouped["amount"] > 0]
    grouped["ratio_pct"] = grouped["buy"] / grouped["amount"] * 100.0
    grouped["source"] = "ifund"
    return grouped[["date", "ratio_pct", "source"]]


@contextmanager
def _ifund_session() -> Iterator[Any]:
    """登录 iFinD，yield THS_DS；退出时登出。"""
    creds = ifund_credentials()
    if creds is None:
        raise RuntimeError("WEB4_IFUND_USER/PASSWORD not set")
    from iFinDPy import THS_DS, THS_iFinDLogin, THS_iFinDLogout

    user, password = creds
    rc = THS_iFinDLogin(user, password)
    if rc not in (0, -201):
        raise RuntimeError(f"iFinD login failed: {rc}")
    try:
        yield THS_DS
    finally:
        try:
            THS_iFinDLogout()
        except Exception:  # noqa: BLE001
            logger.warning("iFinD logout failed", exc_info=True)


def _ds(ths_ds: Any, codes: str, indicators: str, params: str, start: str, end: str) -> pd.DataFrame:
    return _as_dataframe(ths_ds(codes, indicators, params, "", start, end))


def fetch_ifund_spx_vix_pair(start: str, end: str | None = None) -> IngestResult:
    """拉取标普与 VIX 日线并按日期内连接。"""
    if ifund_credentials() is None:
        return IngestResult(pd.DataFrame(), None, "ifund", False, "ifund credentials missing")
    end_dt = end or date.today().isoformat()
    try:
        with _ifund_session() as ths_ds:
            spx = ohlc_frame_from_ifund(
                _ds(ths_ds, SPX_CODE, SPX_INDS, SPX_PARAMS, start, end_dt)
            )
            vix = ohlc_frame_from_ifund(
                _ds(ths_ds, VIX_CODE, VIX_INDS, VIX_PARAMS, start, end_dt)
            )
        if spx.empty or vix.empty:
            return IngestResult(
                pd.DataFrame(), None, "ifund", False, "empty series from ifund"
            )
        u = spx.rename(
            columns={
                "open": "underlying_open",
                "high": "underlying_high",
                "low": "underlying_low",
                "close": "underlying_close",
                "volume": "underlying_volume",
            }
        ).set_index("date")
        v = vix.drop(columns=["volume"], errors="ignore").rename(
            columns={
                "open": "vol_open",
                "high": "vol_high",
                "low": "vol_low",
                "close": "vol_close",
            }
        ).set_index("date")
        df = u.join(v, how="inner").reset_index()
        if df.empty:
            return IngestResult(
                pd.DataFrame(), None, "ifund", False, "no overlapping ifund dates"
            )
        df["underlying_source"] = "ifund"
        df["vol_source"] = "ifund"
        df["source"] = "ifund|ifund"
        latest = {
            "underlying_close": float(df["underlying_close"].iloc[-1]),
            "vol_close": float(df["vol_close"].iloc[-1]),
        }
        return IngestResult(df, latest, "ifund", True)
    except Exception as exc:  # noqa: BLE001
        logger.warning("ifund SPX/VIX fetch failed: %s", exc)
        return IngestResult(pd.DataFrame(), None, "ifund", False, str(exc))


def fetch_ifund_margin_ratio(start: str, end: str | None = None) -> pd.DataFrame:
    """拉取沪深融资买入/成交额比；失败返回空表。"""
    if ifund_credentials() is None:
        return pd.DataFrame(columns=["date", "ratio_pct", "source"])
    end_dt = end or date.today().isoformat()
    try:
        with _ifund_session() as ths_ds:
            raw = _ds(ths_ds, MARGIN_CODES, MARGIN_INDS, MARGIN_PARAMS, start, end_dt)
        return margin_ratio_from_ifund_frame(raw)
    except Exception as exc:  # noqa: BLE001
        logger.warning("ifund margin fetch failed: %s", exc)
        return pd.DataFrame(columns=["date", "ratio_pct", "source"])
