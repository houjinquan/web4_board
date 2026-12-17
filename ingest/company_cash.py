"""Company cash-flow and net share issuance from SEC (Yahoo fallback later)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx
import pandas as pd
import yfinance as yf

from ingest.yahoo import fetch_yahoo_ohlc
from storage.company_cash_store import write_company_cash

COMPANY_FAMILY_TICKERS = (
    "USAR",
    "MP",
    "RKLB",
    "SPCX",
    "TSLA",
    "GOOGL",
    "AAPL",
    "IBM",
    "AMZN",
    "META",
    "MSFT",
    "ORCL",
)

CAPEX_TAB_TICKERS = ("AMZN", "GOOGL", "META", "MSFT", "ORCL", "SPCX")


def capex_cache_id(family_id: str) -> str:
    if family_id == "six":
        return "six"
    return f"capex_{family_id}"

SEC_TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
SEC_FACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json"
OCF_TAG = "NetCashProvidedByUsedInOperatingActivities"
CAPEX_TAGS = (
    "PaymentsToAcquirePropertyPlantAndEquipment",
    "PaymentsToAcquireProductiveAssets",
)
ISSUANCE_TAGS = (
    "ProceedsFromIssuanceOfCommonStock",
    "ProceedsFromIssuanceOrSaleOfEquity",
)
REPURCHASE_TAGS = ("PaymentsForRepurchaseOfCommonStock",)
NET_ISSUANCE_TAGS = ("NetCommonStockIssuance",)


@dataclass(frozen=True)
class YtdPoint:
    end: str
    days: int
    value: float
    start: str | None = None


@dataclass(frozen=True)
class QuarterPoint:
    end: str
    value: float


def sec_headers() -> dict[str, str]:
    ua = os.environ.get(
        "WEB4_SEC_USER_AGENT",
        "web4_board/1.0 (macro research; contact=research@local)",
    )
    return {"User-Agent": ua, "Accept": "application/json"}


def _bucket(days: int) -> str | None:
    if 70 <= days <= 110:
        return "q"
    if 160 <= days <= 200:
        return "h1"
    if 250 <= days <= 290:
        return "m9"
    if 340 <= days <= 380:
        return "fy"
    return None


def discrete_quarters_from_ytd(points: list[YtdPoint]) -> list[QuarterPoint]:
    if not points:
        return []
    by_start: dict[str, list[YtdPoint]] = {}
    for point in points:
        key = point.start or "_chain"
        by_start.setdefault(key, []).append(point)
    out: list[QuarterPoint] = []
    for group in by_start.values():
        ordered = sorted(group, key=lambda p: (p.end, p.days))
        q1 = next((p for p in ordered if _bucket(p.days) == "q"), None)
        h1 = next((p for p in ordered if _bucket(p.days) == "h1"), None)
        m9 = next((p for p in ordered if _bucket(p.days) == "m9"), None)
        fy = next((p for p in ordered if _bucket(p.days) == "fy"), None)
        if q1 is not None:
            out.append(QuarterPoint(end=q1.end, value=q1.value))
        if q1 is not None and h1 is not None:
            out.append(QuarterPoint(end=h1.end, value=h1.value - q1.value))
        if h1 is not None and m9 is not None:
            out.append(QuarterPoint(end=m9.end, value=m9.value - h1.value))
        if m9 is not None and fy is not None:
            out.append(QuarterPoint(end=fy.end, value=fy.value - m9.value))
        elif fy is not None and q1 is None and h1 is None and m9 is None:
            # Annual-only history still needs a visible CapEx/OCF point.
            out.append(QuarterPoint(end=fy.end, value=fy.value))
    out.sort(key=lambda p: p.end)
    return out


def _latest_facts(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    kept: dict[tuple[str, str], dict[str, Any]] = {}
    for row in rows:
        if row.get("form") not in {"10-K", "10-Q", "10-K/A", "10-Q/A"}:
            continue
        start = str(row.get("start") or "")
        end = str(row.get("end") or "")
        if not end:
            continue
        key = (start, end)
        prev = kept.get(key)
        if prev is None or str(row.get("filed") or "") >= str(prev.get("filed") or ""):
            kept[key] = row
    return list(kept.values())


def _points_from_tag(facts: dict[str, Any], tag: str) -> list[YtdPoint]:
    node = (facts.get("us-gaap") or {}).get(tag) or {}
    rows = _latest_facts(list((node.get("units") or {}).get("USD") or []))
    points: list[YtdPoint] = []
    for row in rows:
        start = row.get("start")
        end = row.get("end")
        if not start or not end or row.get("val") is None:
            continue
        days = (pd.Timestamp(end) - pd.Timestamp(start)).days
        points.append(
            YtdPoint(
                end=str(end)[:10],
                days=int(days),
                value=float(row["val"]) / 1e9,
                start=str(start)[:10],
            )
        )
    return points


def _quarter_map(points: list[YtdPoint]) -> dict[str, float]:
    return {p.end: p.value for p in discrete_quarters_from_ytd(points)}


def capex_from_facts(facts: dict[str, Any]) -> pd.DataFrame:
    chosen: dict[str, float] = {}
    for tag in CAPEX_TAGS:
        mapped = _quarter_map(_points_from_tag(facts, tag))
        for end, value in mapped.items():
            chosen.setdefault(end, abs(value))
    if not chosen:
        return pd.DataFrame(columns=["period_end", "capex"])
    rows = [{"period_end": end, "capex": chosen[end]} for end in sorted(chosen)]
    return pd.DataFrame(rows)


def _http_get_json(url: str, client: httpx.Client | None) -> Any:
    own = client is None
    http = client or httpx.Client(timeout=60.0, follow_redirects=True, headers=sec_headers())
    try:
        res = http.get(url, headers=sec_headers())
        res.raise_for_status()
        return res.json()
    finally:
        if own:
            http.close()


def lookup_cik(ticker: str, client: httpx.Client | None = None) -> int | None:
    mapping = _http_get_json(SEC_TICKERS_URL, client)
    want = ticker.upper()
    for row in mapping.values():
        if str(row.get("ticker", "")).upper() == want:
            return int(row["cik_str"])
    return None


def fetch_sec_company_cash(
    ticker: str,
    *,
    client: httpx.Client | None = None,
    facts: dict[str, Any] | None = None,
) -> pd.DataFrame:
    empty = pd.DataFrame(
        columns=["period_end", "ocf", "capex", "gap", "net_share_issuance", "source", "issuance_method"]
    )
    payload = facts
    if payload is None:
        cik = lookup_cik(ticker, client=client)
        if cik is None:
            return empty
        payload = _http_get_json(SEC_FACTS_URL.format(cik=cik), client)
    gaap_facts = payload.get("facts") or payload
    ocf = _quarter_map(_points_from_tag(gaap_facts, OCF_TAG))
    capex_df = capex_from_facts(gaap_facts)
    capex = {str(r.period_end)[:10]: float(r.capex) for r in capex_df.itertuples()}
    net = _quarter_map(_points_from_tag_first(gaap_facts, NET_ISSUANCE_TAGS))
    issued = _quarter_map(_points_from_tag_first(gaap_facts, ISSUANCE_TAGS))
    bought = _quarter_map(_points_from_tag_first(gaap_facts, REPURCHASE_TAGS))
    ends = sorted(set(ocf) | set(capex) | set(net) | set(issued) | set(bought))
    if not ends:
        return empty
    rows = []
    for end in ends:
        ocf_v = ocf.get(end)
        capex_v = capex.get(end)
        gap = None if ocf_v is None or capex_v is None else ocf_v - capex_v
        issuance = net.get(end)
        method = None
        if issuance is not None:
            method = "sec_net"
        elif end in issued or end in bought:
            issuance = issued.get(end, 0.0) - abs(bought.get(end, 0.0))
            method = "sec_legs"
        rows.append(
            {
                "period_end": end,
                "ocf": ocf_v,
                "capex": capex_v,
                "gap": gap,
                "net_share_issuance": issuance,
                "source": "sec",
                "issuance_method": method,
            }
        )
    return pd.DataFrame(rows)


def _points_from_tag_first(facts: dict[str, Any], tags: tuple[str, ...]) -> list[YtdPoint]:
    for tag in tags:
        points = _points_from_tag(facts, tag)
        if points:
            return points
    return []


_SPLIT_RATIOS = (2.0, 3.0, 4.0, 5.0, 8.0, 10.0, 20.0)


def _looks_like_split(prev_shares: float, shares: float) -> bool:
    if prev_shares <= 0 or shares <= 0:
        return False
    ratio = float(shares) / float(prev_shares)
    for split in _SPLIT_RATIOS:
        if abs(ratio - split) / split <= 0.08:
            return True
        inverse = 1.0 / split
        if abs(ratio - inverse) / inverse <= 0.08:
            return True
    return False


def fill_issuance_from_share_change(frame: pd.DataFrame) -> pd.DataFrame:
    out = frame.copy().sort_values("period_end").reset_index(drop=True)
    if "net_share_issuance" not in out.columns:
        out["net_share_issuance"] = pd.NA
    if "issuance_method" not in out.columns:
        out["issuance_method"] = None
    for i in range(1, len(out)):
        current = out.at[i, "net_share_issuance"]
        if current is not None and not pd.isna(current):
            continue
        prev_shares = out.at[i - 1, "shares"] if "shares" in out.columns else None
        shares = out.at[i, "shares"] if "shares" in out.columns else None
        close = out.at[i, "close"] if "close" in out.columns else None
        if pd.isna(prev_shares) or pd.isna(shares) or pd.isna(close):
            continue
        if _looks_like_split(float(prev_shares), float(shares)):
            continue
        delta = float(shares) - float(prev_shares)
        out.at[i, "net_share_issuance"] = delta * float(close) / 1e9
        out.at[i, "issuance_method"] = "share_price"
    return out


def _yahoo_quarter_value(frame: pd.DataFrame, row: str, col) -> float | None:
    if frame is None or frame.empty or row not in frame.index:
        return None
    value = frame.loc[row, col]
    if pd.isna(value):
        return None
    return float(value) / 1e9


def fetch_yahoo_company_cash(ticker: str) -> pd.DataFrame:
    empty = pd.DataFrame(
        columns=["period_end", "ocf", "capex", "gap", "net_share_issuance", "source", "issuance_method"]
    )
    cash = yf.Ticker(ticker).quarterly_cashflow
    if cash is None or cash.empty:
        return empty
    rows = []
    for col in cash.columns:
        ocf = _yahoo_quarter_value(cash, "Operating Cash Flow", col)
        capex_raw = _yahoo_quarter_value(cash, "Capital Expenditure", col)
        capex = None if capex_raw is None else abs(capex_raw)
        issuance = _yahoo_quarter_value(cash, "Net Common Stock Issuance", col)
        gap = None if ocf is None or capex is None else ocf - capex
        rows.append(
            {
                "period_end": pd.Timestamp(col).strftime("%Y-%m-%d"),
                "ocf": ocf,
                "capex": capex,
                "gap": gap,
                "net_share_issuance": issuance,
                "source": "yahoo",
                "issuance_method": "yahoo" if issuance is not None else None,
            }
        )
    if not rows:
        return empty
    return pd.DataFrame(rows).sort_values("period_end").reset_index(drop=True)


def _attach_share_fallback(ticker: str, frame: pd.DataFrame) -> pd.DataFrame:
    if frame.empty:
        return frame
    if frame["net_share_issuance"].notna().all():
        return frame
    out = frame.copy()
    shares = yf.Ticker(ticker).get_shares_full(start="2010-01-01")
    prices = fetch_yahoo_ohlc(ticker, "2010-01-01", auto_adjust=False)
    share_points = []
    if shares is not None and len(shares):
        share_series = shares.copy()
        share_series.index = pd.to_datetime(share_series.index).tz_localize(None)
        for end in out["period_end"]:
            stamp = pd.Timestamp(end)
            hist = share_series[share_series.index <= stamp]
            share_points.append(float(hist.iloc[-1]) if len(hist) else None)
    else:
        share_points = [None] * len(out)
    closes = []
    if prices is not None and not prices.empty:
        px = prices.copy()
        px.index = pd.to_datetime(px.index).tz_localize(None)
        for end in out["period_end"]:
            stamp = pd.Timestamp(end)
            hist = px[px.index <= stamp]
            closes.append(float(hist["close"].iloc[-1]) if len(hist) else None)
    else:
        closes = [None] * len(out)
    out["shares"] = share_points
    out["close"] = closes
    filled = fill_issuance_from_share_change(out)
    return filled.drop(columns=["shares", "close"], errors="ignore")


def refresh_company_cash(ticker: str, data_dir: Path) -> pd.DataFrame:
    frame = fetch_sec_company_cash(ticker)
    if frame.empty or frame["ocf"].dropna().empty:
        frame = fetch_yahoo_company_cash(ticker)
    frame = _attach_share_fallback(ticker, frame)
    if not frame.empty:
        write_company_cash(ticker, frame, data_dir)
    return frame

