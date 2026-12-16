"""Fed EFA equity issuance / retirement CSV ingest."""

from __future__ import annotations

from io import StringIO

import httpx
import pandas as pd

EFA_QUARTERLY_URL = (
    "https://www.federalreserve.gov/releases/efa/"
    "equity-issuance-retirement-quarterly-historical.csv"
)
EFA_MONTHLY_URL = (
    "https://www.federalreserve.gov/releases/efa/"
    "equity-issuance-retirement-monthly-historical.csv"
)

QUARTERLY_COLUMNS = {
    "Issuance, Net": "eq_net",
    "Issuance, Gross": "eq_gross",
    "Retirement, Gross": "eq_retire_gross",
    "Retirements, Repurchases": "eq_buyback",
    "Retirements, Mergers and Acquisitions": "eq_ma",
}
MONTHLY_COLUMNS = {
    "Issuance, IPO": "eq_ipo",
    "Issuance, SEO": "eq_seo",
}
QUARTER_END = {1: "03-31", 2: "06-30", 3: "09-30", 4: "12-31"}
EFA_SYMBOLS = frozenset({*QUARTERLY_COLUMNS.values(), *MONTHLY_COLUMNS.values()})
FRED_NET_ISSUANCE_SAAR = "BOGZ1FA103164155Q"


def fred_saar_millions_to_quarterly_billions(value: float) -> float:
    return float(value) / 4 / 1000


def _strip_columns(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out.columns = [str(col).strip() for col in out.columns]
    return out


def _quarter_end(label: str) -> str | None:
    text = str(label).strip()
    if ":Q" not in text:
        return None
    year, quarter = text.split(":Q", 1)
    try:
        q = int(quarter)
        y = int(year)
    except ValueError:
        return None
    suffix = QUARTER_END.get(q)
    if suffix is None:
        return None
    return f"{y:04d}-{suffix}"


def parse_efa_quarterly_csv(text: str) -> pd.DataFrame:
    raw = _strip_columns(pd.read_csv(StringIO(text)))
    rows: dict[str, list] = {"date": []}
    for dest in QUARTERLY_COLUMNS.values():
        rows[dest] = []
    for rec in raw.to_dict(orient="records"):
        date = _quarter_end(rec.get("Date", ""))
        if not date:
            continue
        rows["date"].append(date)
        for src, dest in QUARTERLY_COLUMNS.items():
            rows[dest].append(pd.to_numeric(rec.get(src), errors="coerce"))
    return pd.DataFrame(rows)


def parse_efa_monthly_csv(text: str) -> pd.DataFrame:
    raw = _strip_columns(pd.read_csv(StringIO(text)))
    out = pd.DataFrame()
    out["date"] = pd.to_datetime(raw["Date"], errors="coerce").dt.strftime("%Y-%m-%d")
    for src, dest in MONTHLY_COLUMNS.items():
        out[dest] = pd.to_numeric(raw[src], errors="coerce")
    return out.dropna(subset=["date"]).reset_index(drop=True)


def _download(url: str, client: httpx.Client | None) -> str:
    own = client is None
    http = client or httpx.Client(timeout=30.0, follow_redirects=True)
    try:
        res = http.get(url, headers={"User-Agent": "web4_board"})
        res.raise_for_status()
        return res.text
    finally:
        if own:
            http.close()


def fetch_efa_series(
    symbol: str,
    start: str,
    *,
    client: httpx.Client | None = None,
) -> pd.DataFrame:
    empty = pd.DataFrame(columns=["date", "value", "source"])
    if symbol not in EFA_SYMBOLS:
        return empty
    if symbol in MONTHLY_COLUMNS.values():
        parsed = parse_efa_monthly_csv(_download(EFA_MONTHLY_URL, client))
    else:
        parsed = parse_efa_quarterly_csv(_download(EFA_QUARTERLY_URL, client))
    if parsed.empty or symbol not in parsed.columns:
        return empty
    out = pd.DataFrame(
        {
            "date": pd.to_datetime(parsed["date"]).dt.normalize(),
            "value": pd.to_numeric(parsed[symbol], errors="coerce"),
            "source": "efa",
        }
    ).dropna(subset=["value"])
    if start:
        out = out[out["date"] >= pd.Timestamp(start)]
    return out.sort_values("date").reset_index(drop=True)
