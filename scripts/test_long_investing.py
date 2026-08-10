"""Test long-range Investing historical fetch."""
from ingest.investing_hk import fetch_investing_api

for slug in ["hsi-volatility", "hscei-volatility", "nikkei-volatility"]:
    r = fetch_investing_api(slug, start="2016-08-12")
    print(
        slug,
        "ok=", r.ok,
        "rows=", len(r.bars),
        "err=", r.error,
        "range=",
        None if r.bars.empty else (r.bars["date"].min().date(), r.bars["date"].max().date()),
        "last=", None if not r.latest else r.latest["vol_close"],
    )
