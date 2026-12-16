"""Per-ticker company cash parquet."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

COLUMNS = (
    "period_end",
    "ocf",
    "capex",
    "gap",
    "net_share_issuance",
    "source",
    "issuance_method",
)


def company_cash_path(data_dir: Path, ticker: str) -> Path:
    return data_dir / "parquet" / "company_cash" / f"{ticker.upper()}.parquet"


def read_company_cash(ticker: str, data_dir: Path) -> pd.DataFrame:
    path = company_cash_path(data_dir, ticker)
    if not path.exists():
        return pd.DataFrame(columns=list(COLUMNS))
    df = pd.read_parquet(path)
    df["period_end"] = pd.to_datetime(df["period_end"]).dt.strftime("%Y-%m-%d")
    return df.sort_values("period_end").reset_index(drop=True)


def write_company_cash(ticker: str, frame: pd.DataFrame, data_dir: Path) -> None:
    path = company_cash_path(data_dir, ticker)
    path.parent.mkdir(parents=True, exist_ok=True)
    out = frame.copy()
    for col in COLUMNS:
        if col not in out.columns:
            out[col] = None
    out["period_end"] = pd.to_datetime(out["period_end"]).dt.strftime("%Y-%m-%d")
    out[list(COLUMNS)].to_parquet(path, index=False)
