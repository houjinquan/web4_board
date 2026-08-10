"""Probe HK/JP vol index data sources."""
from __future__ import annotations

import re

import httpx

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "zh-HK,zh;q=0.9,en;q=0.8",
    "Accept": "text/html,application/xhtml+xml",
}

SOURCES = [
    ("hk_investing_vhsi", "https://hk.investing.com/indices/hsi-volatility-historical-data"),
    ("hk_investing_vhscei", "https://hk.investing.com/indices/hscei-volatility-historical-data"),
    ("cn_investing_vhscei", "https://cn.investing.com/indices/hscei-volatility-historical-data"),
    ("www_investing_vhscei", "https://www.investing.com/indices/hscei-volatility-historical-data"),
    ("hk_investing_jniv", "https://hk.investing.com/indices/nikkei-volatility-index-historical-data"),
    ("msn_jniv", "https://assets.msn.com/service/Finance/Charts?ids=c6qtr7&interval=1D&timespan=3M"),
    ("hsi_factsheet", "https://www.hsi.com.hk/static/uploads/contents/en/dl_centre/factsheets/vhsceie.pdf"),
]


def probe_url(name: str, url: str) -> None:
    try:
        r = httpx.get(url, headers=HEADERS, timeout=30.0, follow_redirects=True)
        text = r.text[:5000]
        rows = re.findall(r"(\d{4}年\d{2}月\d{2}日|\d{4}-\d{2}-\d{2})", text)
        print(f"[{name}] status={r.status_code} len={len(r.text)} date_hits={len(rows)} sample_dates={rows[:3]}")
        if "historical" in url and r.status_code == 200:
            close_hits = re.findall(r"<td[^>]*>([\d.]+)</td>", text)
            print(f"  numeric_cells_sample={close_hits[:5]}")
    except Exception as exc:  # noqa: BLE001
        print(f"[{name}] ERR {exc}")


def main() -> None:
    for name, url in SOURCES:
        probe_url(name, url)


if __name__ == "__main__":
    main()
