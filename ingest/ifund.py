"""同花顺 iFinD：本机登录后拉沪深融资比。阿里云不要 import iFinDPy。"""

from __future__ import annotations

import logging
import os
from contextlib import contextmanager
from datetime import date
from typing import Any, Iterator

import pandas as pd

logger = logging.getLogger(__name__)

USER_ENV = "WEB4_IFUND_USER"
PASSWORD_ENV = "WEB4_IFUND_PASSWORD"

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
