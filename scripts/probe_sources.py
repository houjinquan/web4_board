"""Probe external data sources for vol indices."""
from __future__ import annotations

import akshare as ak
import yfinance as yf

SYMBOLS = ["^JNIV", "^VHSI", "^VHSCEI", "JNIV", "VHSI", "VHSCEI"]

print("=== Yahoo probe ===")
for sym in SYMBOLS:
    try:
        d = yf.download(sym, start="2024-01-01", progress=False, auto_adjust=False)
        print(sym, "rows", len(d), "empty", d.empty)
    except Exception as e:
        print(sym, "ERR", e)

print("\n=== AKShare QVIX ===")
for fn in ["index_option_50etf_qvix", "index_option_300etf_qvix"]:
    try:
        df = getattr(ak, fn)()
        print(fn, "rows", len(df), "cols", list(df.columns)[:5])
    except Exception as e:
        print(fn, "ERR", e)
