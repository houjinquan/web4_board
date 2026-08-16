"""沪深融资买入额/成交额：iFinD 优先，失败走 AKShare。"""

from __future__ import annotations

import logging
from datetime import date

import akshare as ak
import pandas as pd

from ingest.ifund import fetch_ifund_margin_ratio

logger = logging.getLogger(__name__)


def combine_margin_buy_to_turnover(
    sh_buy: pd.DataFrame,
    sz_buy: pd.DataFrame,
    sh_amt: pd.DataFrame,
    sz_amt: pd.DataFrame,
    source: str = "akshare",
) -> pd.DataFrame:
    """(沪+深融资买入) / (沪+深成交额)，单位为百分比。"""
    buy = _sum_named(sh_buy, sz_buy, "buy")
    amt = _sum_named(sh_amt, sz_amt, "amount")
    merged = buy.join(amt, how="inner")
    merged = merged[merged["amount"] > 0]
    if merged.empty:
        return pd.DataFrame(columns=["date", "ratio_pct", "source"])
    out = merged.reset_index()
    out["ratio_pct"] = out["buy"] / out["amount"] * 100.0
    out["source"] = source
    return out[["date", "ratio_pct", "source"]]


def _sum_named(left: pd.DataFrame, right: pd.DataFrame, value_col: str) -> pd.DataFrame:
    a = left.copy()
    b = right.copy()
    a["date"] = pd.to_datetime(a["date"]).dt.normalize()
    b["date"] = pd.to_datetime(b["date"]).dt.normalize()
    a = a.groupby("date", as_index=True)[value_col].sum()
    b = b.groupby("date", as_index=True)[value_col].sum()
    return pd.DataFrame({value_col: a.add(b, fill_value=0.0)})


def _pick(df: pd.DataFrame, *names: str) -> str | None:
    lower = {str(c).lower(): c for c in df.columns}
    for name in names:
        if name in df.columns:
            return name
        if name.lower() in lower:
            return lower[name.lower()]
    return None


def _to_named(df: pd.DataFrame, value_names: tuple[str, ...], out_name: str) -> pd.DataFrame:
    if df is None or df.empty:
        return pd.DataFrame(columns=["date", out_name])
    date_col = _pick(df, "date", "日期", "信用交易日期", "time")
    value_col = _pick(df, *value_names)
    if date_col is None or value_col is None:
        return pd.DataFrame(columns=["date", out_name])
    out = pd.DataFrame(
        {
            "date": pd.to_datetime(df[date_col]).dt.normalize(),
            out_name: pd.to_numeric(df[value_col], errors="coerce"),
        }
    )
    return out.dropna()


def fetch_akshare_margin_ratio(start: str, end: str | None = None) -> pd.DataFrame:
    """上交所融资 + 深市两融 + 上证/深证成指成交额。"""
    end_dt = end or date.today().isoformat()
    start_compact = start.replace("-", "")
    end_compact = end_dt.replace("-", "")
    sh_buy = _to_named(
        ak.stock_margin_sse(start_date=start_compact, end_date=end_compact),
        ("融资买入额", "buy"),
        "buy",
    )
    sz_buy = _to_named(
        ak.macro_china_market_margin_sz(),
        ("融资买入额", "buy"),
        "buy",
    )
    sh_amt = _to_named(
        ak.stock_zh_index_daily_em(
            symbol="sh000001", start_date=start_compact, end_date=end_compact
        ),
        ("amount", "成交额"),
        "amount",
    )
    sz_amt = _to_named(
        ak.stock_zh_index_daily_em(
            symbol="sz399106", start_date=start_compact, end_date=end_compact
        ),
        ("amount", "成交额"),
        "amount",
    )
    out = combine_margin_buy_to_turnover(sh_buy, sz_buy, sh_amt, sz_amt, source="akshare")
    return out[out["date"] >= pd.to_datetime(start)].reset_index(drop=True)


def fetch_margin_ratio(start: str, end: str | None = None) -> pd.DataFrame:
    """对外入口：iFinD 有数据则用之，否则 AKShare。"""
    ifund = fetch_ifund_margin_ratio(start, end)
    if not ifund.empty:
        return ifund
    try:
        return fetch_akshare_margin_ratio(start, end)
    except Exception as exc:  # noqa: BLE001
        logger.warning("akshare margin ratio failed: %s", exc)
        return pd.DataFrame(columns=["date", "ratio_pct", "source"])

