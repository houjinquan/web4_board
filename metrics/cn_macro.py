"""中国宏观聚合：融资融券日频、IPO 与增减持的周/月计数。"""

from __future__ import annotations

from typing import Any

import pandas as pd

IPO_VENUES = {
    "沪主板": "sh_main",
    "深主板": "sz_main",
    "创业板": "chinext",
    "科创板": "star",
    "北交所": "bse",
}
IPO_COLUMNS = ["total", "sh_main", "sz_main", "chinext", "star", "bse"]

HOLDER_DIRECTIONS = {"增持": "buy", "减持": "sell"}
HOLDER_MARKETS = {"二级市场", "大宗交易", "二级市场以及大宗交易"}
HOLDER_COLUMNS = ["buy_count", "sell_count", "buy_value", "sell_value"]

MARGIN_FIELDS = {
    "FIN_BALANCE": "fin_balance",
    "FIN_BUY_AMT": "fin_buy_amt",
    "LOAN_BALANCE": "loan_balance",
    "LOAN_SELL_AMT": "loan_sell_amt",
    "MARGIN_BALANCE": "margin_balance",
    "BALANCE_RATIO": "balance_ratio",
    "TRADE_AMT_RATIO": "trade_amt_ratio",
    "SECURITY_ORG_NUM": "security_org_num",
    "OPERATEDEPT_NUM": "operate_dept_num",
    "PERSONAL_INVESTOR_NUM": "personal_investor_num",
    "ORG_INVESTOR_NUM": "org_investor_num",
    "INVESTOR_NUM": "investor_num",
    "MARGINLIAB_INVESTOR_NUM": "marginliab_investor_num",
    "TOTAL_GUARANTEE": "total_guarantee",
    "AVG_GUARANTEE_RATIO": "avg_guarantee_ratio",
}
MARGIN_UNITS = {
    "fin_balance": "yi",
    "fin_buy_amt": "yi",
    "loan_balance": "yi",
    "loan_sell_amt": "yi",
    "margin_balance": "yi",
    "balance_ratio": "pct",
    "trade_amt_ratio": "pct",
    "security_org_num": "count",
    "operate_dept_num": "count",
    "personal_investor_num": "count",
    "org_investor_num": "count",
    "investor_num": "count",
    "marginliab_investor_num": "count",
    "total_guarantee": "yi",
    "avg_guarantee_ratio": "pct",
}


def _bucket(day: pd.Timestamp, freq: str) -> pd.Timestamp:
    ts = pd.Timestamp(day).normalize()
    if freq == "weekly":
        return ts - pd.Timedelta(days=int(ts.weekday()))
    return ts.replace(day=1)


def _period_index(start: pd.Timestamp, end: pd.Timestamp, freq: str) -> pd.DatetimeIndex:
    if freq == "weekly":
        return pd.date_range(start, end, freq="W-MON")
    return pd.date_range(start, end, freq="MS")


def _empty_block(columns: list[str]) -> dict[str, Any]:
    return {"dates": [], "columns": {key: [] for key in columns}}


def _block_from_frame(frame: pd.DataFrame, columns: list[str]) -> dict[str, Any]:
    dates = [pd.Timestamp(d).strftime("%Y-%m-%d") for d in frame.index]
    out_cols: dict[str, list[float]] = {}
    for key in columns:
        series = frame[key] if key in frame.columns else 0
        out_cols[key] = [float(v) for v in series]
    return {"dates": dates, "columns": out_cols}


def aggregate_ipo(rows: pd.DataFrame, freq: str) -> dict[str, Any]:
    """按受理日、每家公司一次，周/月计数。空档记 0。合计为五个上市地之和。"""
    if rows is None or rows.empty:
        return _empty_block(IPO_COLUMNS)
    work = rows.copy()
    work["org_code"] = work["org_code"].astype(str).str.strip()
    work = work[work["org_code"] != ""]
    work = work.drop_duplicates(subset=["org_code"], keep="first")
    work = work[work["market"].isin(IPO_VENUES)]
    if work.empty:
        return _empty_block(IPO_COLUMNS)
    work["accept_date"] = pd.to_datetime(work["accept_date"])
    work["bucket"] = work["accept_date"].map(lambda day: _bucket(day, freq))
    work["venue"] = work["market"].map(IPO_VENUES)
    counts = (
        work.groupby(["bucket", "venue"], observed=True)
        .size()
        .unstack(fill_value=0)
    )
    start = work["bucket"].min()
    end = work["bucket"].max()
    periods = _period_index(start, end, freq)
    counts = counts.reindex(periods, fill_value=0)
    for key in IPO_VENUES.values():
        if key not in counts.columns:
            counts[key] = 0
    counts["total"] = counts[list(IPO_VENUES.values())].sum(axis=1)
    return _block_from_frame(counts, IPO_COLUMNS)


def aggregate_holder(rows: pd.DataFrame, freq: str) -> dict[str, Any]:
    """按公告日统计增持/减持公告数和市值（亿元）。市值 = 最新价 × 万股 / 10000。"""
    if rows is None or rows.empty:
        return _empty_block(HOLDER_COLUMNS)
    work = rows.copy()
    work = work[work["direction"].isin(HOLDER_DIRECTIONS)]
    work = work[work["market"].isin(HOLDER_MARKETS)]
    if work.empty:
        return _empty_block(HOLDER_COLUMNS)
    work["notice_date"] = pd.to_datetime(work["notice_date"])
    work["change_num"] = pd.to_numeric(work["change_num"], errors="coerce").abs()
    work["newest_price"] = pd.to_numeric(work["newest_price"], errors="coerce")
    work = work.dropna(subset=["change_num", "newest_price"])
    if work.empty:
        return _empty_block(HOLDER_COLUMNS)
    work["bucket"] = work["notice_date"].map(lambda day: _bucket(day, freq))
    work["side"] = work["direction"].map(HOLDER_DIRECTIONS)
    work["value"] = work["newest_price"] * work["change_num"] / 10000.0
    grouped = work.groupby(["bucket", "side"], observed=True)
    count = grouped.size().unstack(fill_value=0)
    value = grouped["value"].sum().unstack(fill_value=0)
    start = work["bucket"].min()
    end = work["bucket"].max()
    periods = _period_index(start, end, freq)
    count = count.reindex(periods, fill_value=0)
    value = value.reindex(periods, fill_value=0)
    frame = pd.DataFrame(index=periods)
    frame["buy_count"] = count["buy"] if "buy" in count.columns else 0
    frame["sell_count"] = count["sell"] if "sell" in count.columns else 0
    frame["buy_value"] = value["buy"] if "buy" in value.columns else 0
    frame["sell_value"] = value["sell"] if "sell" in value.columns else 0
    return _block_from_frame(frame, HOLDER_COLUMNS)


def margin_frame_from_rows(rows: list[dict[str, Any]]) -> pd.DataFrame:
    """东财融资融券账户统计行 → 日频表。"""
    if not rows:
        return pd.DataFrame(columns=["date", *MARGIN_FIELDS.values()])
    raw = pd.DataFrame(rows)
    out = pd.DataFrame()
    out["date"] = pd.to_datetime(raw["STATISTICS_DATE"]).dt.normalize()
    for src, dest in MARGIN_FIELDS.items():
        if src in raw.columns:
            out[dest] = pd.to_numeric(raw[src], errors="coerce")
    out = out.dropna(subset=["date"]).drop_duplicates("date", keep="last")
    return out.sort_values("date").reset_index(drop=True)


def ipo_frame_from_rows(rows: list[dict[str, Any]]) -> pd.DataFrame:
    if not rows:
        return pd.DataFrame(columns=["org_code", "accept_date", "market"])
    raw = pd.DataFrame(rows)
    out = pd.DataFrame(
        {
            "org_code": raw.get("ORG_CODE", pd.Series(dtype=str)).astype(str).str.strip(),
            "accept_date": pd.to_datetime(raw["ACCEPT_DATE"]).dt.normalize(),
            "market": raw.get("PREDICT_LISTING_MARKET", pd.Series(dtype=str)).astype(str),
        }
    )
    out = out.dropna(subset=["accept_date"])
    out = out[out["org_code"] != ""]
    return out.drop_duplicates("org_code", keep="first").reset_index(drop=True)


def holder_frame_from_rows(rows: list[dict[str, Any]]) -> pd.DataFrame:
    columns = [
        "notice_date",
        "security_code",
        "holder_name",
        "direction",
        "start_date",
        "end_date",
        "market",
        "change_num",
        "newest_price",
    ]
    if not rows:
        return pd.DataFrame(columns=columns)
    raw = pd.DataFrame(rows)
    out = pd.DataFrame(
        {
            "notice_date": pd.to_datetime(raw["NOTICE_DATE"]).dt.normalize(),
            "security_code": raw.get("SECURITY_CODE", pd.Series(dtype=str)).astype(str),
            "holder_name": raw.get("HOLDER_NAME", pd.Series(dtype=str)).astype(str),
            "direction": raw.get("DIRECTION", pd.Series(dtype=str)).astype(str),
            "start_date": pd.to_datetime(raw.get("START_DATE"), errors="coerce").dt.normalize(),
            "end_date": pd.to_datetime(raw.get("END_DATE"), errors="coerce").dt.normalize(),
            "market": raw.get("MARKET", pd.Series(dtype=str)).astype(str),
            "change_num": pd.to_numeric(raw.get("CHANGE_NUM"), errors="coerce").abs(),
            "newest_price": pd.to_numeric(raw.get("NEWEST_PRICE"), errors="coerce"),
        }
    )
    return out.dropna(subset=["notice_date", "change_num", "newest_price"]).reset_index(drop=True)


def margin_snapshot(frame: pd.DataFrame) -> dict[str, Any]:
    """总览卡用的融资余额：最新交易日与前一交易日。"""
    if frame is None or frame.empty or "fin_balance" not in frame.columns:
        return {"latest": None, "previous": None, "as_of": None}
    ordered = frame.dropna(subset=["fin_balance"]).sort_values("date")
    if ordered.empty:
        return {"latest": None, "previous": None, "as_of": None}
    latest = float(ordered.iloc[-1]["fin_balance"])
    previous = float(ordered.iloc[-2]["fin_balance"]) if len(ordered) >= 2 else None
    as_of = pd.Timestamp(ordered.iloc[-1]["date"]).strftime("%Y-%m-%d")
    return {"latest": latest, "previous": previous, "as_of": as_of}
